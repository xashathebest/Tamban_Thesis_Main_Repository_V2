"""Durable single-worker queue. Model inference never owns the SQLite lock."""
from copy import deepcopy
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

from src.annotation.store import AnnotationStore, AnnotationError, RevisionConflict

EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}


class BatchQueue:
    def __init__(self, store):
        self.store = store
        with store.connection(write=True) as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS annotation_queue (
                  source TEXT PRIMARY KEY, image_id TEXT, state TEXT NOT NULL DEFAULT 'pending',
                  priority INTEGER NOT NULL DEFAULT 0, error TEXT, seconds REAL NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS annotation_worker (
                  id INTEGER PRIMARY KEY CHECK(id=1), token TEXT, pid INTEGER, born REAL,
                  state TEXT NOT NULL, heartbeat REAL, started REAL);
                INSERT OR IGNORE INTO annotation_worker(id,state) VALUES(1,'idle');
            ''')
            if 'dataset_id' not in {r[1] for r in db.execute('PRAGMA table_info(annotation_queue)')}:
                db.execute('ALTER TABLE annotation_queue ADD COLUMN dataset_id TEXT')
            if 'regenerate' not in {r[1] for r in db.execute('PRAGMA table_info(annotation_queue)')}:
                db.execute('ALTER TABLE annotation_queue ADD COLUMN regenerate INTEGER NOT NULL DEFAULT 0')

    def settings(self):
        with self.store.connection() as db:
            row = db.execute("SELECT value FROM meta WHERE key='preparation_settings'").fetchone()
        return {'buffer_size': 30, 'enabled': True, **(json.loads(row[0]) if row else {})}

    def configure(self, changes):
        settings = {**self.settings(), **changes}
        size = settings.get('buffer_size')
        if isinstance(size, bool) or not isinstance(size, int) or not 20 <= size <= 200:
            raise AnnotationError('Prepared image buffer must contain between 20 and 200 images.')
        with self.store.connection(write=True) as db:
            db.execute("INSERT OR REPLACE INTO meta VALUES ('preparation_settings',?)", (json.dumps(settings),))
        return settings

    def ensure_running(self):
        self.recover()
        if not self.settings()['enabled']:
            return self.status()
        return self.start()

    @staticmethod
    def alive(pid, born):
        if not pid or not born:
            return False
        import psutil
        try:
            process = psutil.Process(pid)
            return abs(process.create_time() - born) < .01 and process.is_running()
        except psutil.Error:
            return False

    def recover(self):
        with self.store.connection(write=True) as db:
            token, pid, born, state, heartbeat = db.execute('SELECT token,pid,born,state,heartbeat FROM annotation_worker').fetchone()
            if state in {'starting', 'running', 'pausing', 'cancelling'} and not self.alive(pid, born):
                if state == 'starting' and heartbeat and time.time() - heartbeat < 30:
                    return
                db.execute("UPDATE annotation_worker SET state='interrupted',pid=NULL,born=NULL")
                db.execute("UPDATE annotation_queue SET state='pending',error='Worker stopped; safe to resume' WHERE state='processing'")

    def status(self):
        self.recover()
        with self.store.connection() as db:
            row = db.execute('SELECT state,pid,heartbeat,started FROM annotation_worker').fetchone()
            counts = dict(db.execute('SELECT state,count(*) FROM annotation_queue GROUP BY state'))
            seconds, done = db.execute("SELECT COALESCE(sum(seconds),0),count(*) FROM annotation_queue WHERE state IN ('completed','difficult')").fetchone()
            current = db.execute("SELECT source,image_id FROM annotation_queue WHERE state='processing'").fetchone()
            failed = [{'source': r[0], 'error': r[1]} for r in db.execute("SELECT source,error FROM annotation_queue WHERE state='failed' LIMIT 20")]
            approved, ready, difficult, reviewed, review_ms = db.execute("""
                SELECT COALESCE(sum(json_extract(i.document,'$.status') IN ('approved','manual_verified')),0),
                    COALESCE(sum(q.state IN ('completed','cached','difficult') AND json_array_length(i.document,'$.annotations')>0 AND json_extract(i.document,'$.status') NOT IN ('approved','manual_verified','rejected')),0),
                    COALESCE(sum((q.state='difficult' OR json_extract(i.document,'$.metadata.library_review_status')='needs_correction') AND json_extract(i.document,'$.status') NOT IN ('approved','manual_verified')),0),
                    count(json_extract(i.document,'$.metadata.human_review.review_time_ms')),
                    COALESCE(sum(json_extract(i.document,'$.metadata.human_review.review_time_ms')),0)
                FROM annotation_queue q LEFT JOIN images i ON i.id=q.image_id
            """).fetchone()
        speed = done / seconds if seconds else None
        average = review_ms / reviewed / 1000 if reviewed else None
        settings = self.settings()
        return {'state': row[0], 'pid': row[1], 'heartbeat': row[2], 'counts': counts, 'total': sum(counts.values()),
                'current': current, 'images_per_minute': speed * 60 if speed else None,
                'eta_seconds': counts.get('pending', 0) / speed if speed else None, 'failures': failed,
                'approved': approved, 'prepared': ready, 'difficult': difficult, 'pending_review': sum(counts.values())-approved,
                'average_review_seconds': average, 'review_eta_seconds': average*(sum(counts.values())-approved) if average else None,
                'buffer_size': settings['buffer_size'], 'buffer_ready': min(ready,settings['buffer_size']),
                'enabled': settings['enabled'], 'batch_size': 2,
                'batch_policy': 'Batched fish crops; durable full-image queue and shared SAM embeddings.'}

    def register(self, directory):
        root = Path(directory).expanduser().resolve()
        if not root.is_dir():
            raise AnnotationError('Dataset directory does not exist.')
        paths = sorted(p for p in root.rglob('*') if p.is_file() and p.suffix.lower() in EXTENSIONS)
        dataset_id = 'annotation-folder-' + hashlib.sha256(str(root).encode()).hexdigest()[:12]
        with self.store.connection(write=True) as db:
            entry = db.execute("SELECT value FROM meta WHERE key='annotation_datasets'").fetchone()
            datasets = json.loads(entry[0]) if entry else []
            if not any(d['id'] == dataset_id for d in datasets):
                datasets.append({'id': dataset_id, 'name': root.name, 'source_type': 'image_folder',
                                 'source_path': str(root), 'status': 'ready', 'training_certified': False})
                db.execute("INSERT OR REPLACE INTO meta VALUES ('annotation_datasets',?)", (json.dumps(datasets),))
            db.executemany('INSERT OR IGNORE INTO annotation_queue(source,dataset_id) VALUES(?,?)', [(str(p),dataset_id) for p in paths])
            db.execute('UPDATE annotation_queue SET dataset_id=? WHERE dataset_id IS NULL AND source LIKE ?', (dataset_id, str(root) + os.sep + '%'))
        return {'discovered': len(paths), **self.status()}

    def register_saved(self, dataset_id=None):
        from src.annotation.primary_baseline import dataset_id as identity
        documents = self.store.list()['images']
        if dataset_id is not None and dataset_id not in {d['id'] for d in self.store.datasets()['datasets']}:
            raise AnnotationError('Choose a registered dataset before starting auto-annotation.')
        pending = [d for d in documents if d['status'] == 'unreviewed' and not d['annotation_count'] and not d.get('baseline')
                   and (dataset_id is None or identity(d) == dataset_id)]
        with self.store.connection(write=True) as db:
            for d in pending:
                if db.execute('SELECT 1 FROM annotation_queue WHERE image_id=? LIMIT 1', (d['id'],)).fetchone():
                    continue  # Folder jobs already own this uploaded image.
                db.execute('INSERT OR IGNORE INTO annotation_queue(source,image_id,dataset_id) VALUES(?,?,?)',
                           (str(self.store.root / d['original_path']), d['id'], identity(d)))
        return len(pending)

    def register_mask_refresh(self, dataset_id=None):
        from src.annotation.engine import needs_fish_mask_refresh
        from src.annotation.primary_baseline import dataset_id as identity
        refreshed = 0
        # Requeue existing records; originals and earlier label revisions stay
        # intact. The worker rechecks eligibility just before inference.
        with self.store.connection(write=True) as db:
            rows = db.execute('SELECT q.source,i.document FROM annotation_queue q JOIN images i ON i.id=q.image_id WHERE q.state IN (\'completed\',\'cached\')').fetchall()
            for source, serialized in rows:
                document = json.loads(serialized)
                if needs_fish_mask_refresh(document) and (dataset_id is None or identity(document) == dataset_id):
                    db.execute("UPDATE annotation_queue SET state='pending',priority=100,error=NULL WHERE source=?", (source,))
                    refreshed += 1
        return refreshed

    def start(self, retry=False):
        self.recover()
        token = uuid.uuid4().hex
        with self.store.connection(write=True) as db:
            state = db.execute('SELECT state FROM annotation_worker').fetchone()[0]
            if state in {'starting', 'running', 'pausing', 'cancelling'}:
                return {'state': state, 'already_active': True}
            if retry:
                db.execute("UPDATE annotation_queue SET state='pending',error=NULL WHERE state='failed'")
            if not db.execute("SELECT 1 FROM annotation_queue WHERE state='pending' LIMIT 1").fetchone():
                return {'state': 'completed', 'message': 'No images need auto-annotation. Open review to approve saved annotations.'}
            db.execute("UPDATE annotation_worker SET state='starting',token=?,pid=NULL,born=NULL,heartbeat=?,started=?", (token, time.time(), time.time()))
        log = self.store.root / 'batch-worker.log'
        try:
            with log.open('ab') as stream:
                subprocess.Popen([sys.executable, '-u', '-m', 'src.annotation.batch', '--root', str(self.store.root), '--token', token],
                    cwd=Path(__file__).resolve().parents[2], stdout=stream, stderr=stream,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        except Exception:
            with self.store.connection(write=True) as db:
                db.execute("UPDATE annotation_worker SET state='failed' WHERE token=?", (token,))
            raise
        return self.status()

    def control(self, action):
        if action in {'resume', 'retry'}:
            self.configure({'enabled': True})
            return self.start(retry=action == 'retry')
        if action not in {'pause', 'cancel'}:
            raise AnnotationError('Choose pause, resume, cancel, or retry.')
        self.configure({'enabled': False})
        with self.store.connection(write=True) as db:
            db.execute('UPDATE annotation_worker SET state=? WHERE state IN (?,?,?)',
                       ('pausing' if action == 'pause' else 'cancelling', 'starting', 'running', 'pausing'))
        return self.status()

    def prioritize(self, image_id, upcoming=None):
        size = self.settings()['buffer_size']
        with self.store.connection(write=True) as db:
            ids = list(dict.fromkeys([image_id, *(upcoming or [])]))[:size+1]
            for index, identity in enumerate(ids):
                db.execute("UPDATE annotation_queue SET priority=? WHERE image_id=? AND state='pending'", (10000-index, identity))

    def invalidate_predictions(self, version):
        """Requeue obsolete machine predictions only; preserve every human edit."""
        with self.store.connection(write=True) as db:
            rows = db.execute("SELECT q.source,i.document FROM annotation_queue q JOIN images i ON q.image_id=i.id WHERE q.state NOT IN ('processing','failed')").fetchall()
            changed = []
            for source, raw in rows:
                d=json.loads(raw)
                old=d.get('automation') or {}
                if d.get('baseline') or d['status']!='unreviewed' or d.get('metadata',{}).get('human_review') or d.get('metadata',{}).get('library_review_status') or any(a.get('source')=='user' or a.get('status') in {'corrected','approved','manual_verified'} for a in d['annotations']):
                    continue
                if old and (old.get('mask_pipeline_version')!=4 or old.get('prediction_model_version')!=version):
                    changed.append((source,))
            db.executemany("UPDATE annotation_queue SET state='pending',regenerate=1,error=NULL WHERE source=?", changed)
        return len(changed)

    def run(self, token, engine=None):
        import psutil
        from src.annotation.engine import AnnotationEngine, needs_fish_mask_refresh
        engine = engine or AnnotationEngine(self.store)
        with self.store.connection(write=True) as db:
            row = db.execute('SELECT token,state FROM annotation_worker').fetchone()
            if row != (token, 'starting'):
                if row[0] == token and row[1] in {'pausing', 'cancelling'}:
                    db.execute('UPDATE annotation_worker SET state=?', ('paused' if row[1] == 'pausing' else 'cancelled',))
                return
            db.execute("UPDATE annotation_worker SET state='running',pid=?,born=?,heartbeat=?", (os.getpid(), psutil.Process().create_time(), time.time()))
        try:
            checked_version = None
            while True:
                if hasattr(engine, 'load'):
                    engine.load()
                    if engine.version != checked_version:
                        self.invalidate_predictions(engine.version)
                        checked_version = engine.version
                with self.store.connection(write=True) as db:
                    state, owner = db.execute('SELECT state,token FROM annotation_worker').fetchone()
                    if owner != token:
                        return
                    if state != 'running':
                        db.execute('UPDATE annotation_worker SET state=?', ('paused' if state == 'pausing' else 'cancelled',))
                        break
                    row = db.execute("SELECT source,image_id,dataset_id,regenerate FROM annotation_queue WHERE state='pending' ORDER BY priority DESC,source LIMIT 1").fetchone()
                    if row is None:
                        db.execute("UPDATE annotation_worker SET state='completed'")
                        break
                    source, image_id, dataset_id, regenerate = row
                    db.execute("UPDATE annotation_queue SET state='processing',error=NULL WHERE source=?", (source,))
                    db.execute('UPDATE annotation_worker SET heartbeat=?', (time.time(),))
                start = time.perf_counter()
                try:
                    if image_id is None:
                        path = Path(source)
                        doc = self.store.upload(path.read_bytes(), path.name, dataset_id=dataset_id)
                        image_id = doc['id']
                        with self.store.connection(write=True) as db:
                            db.execute('UPDATE annotation_queue SET image_id=? WHERE source=?', (image_id, source))
                    doc = self.store.get(image_id)
                    if needs_fish_mask_refresh(doc) or regenerate and doc['status']=='unreviewed' and not doc.get('baseline') and not doc.get('metadata',{}).get('human_review') and not doc.get('metadata',{}).get('library_review_status') and not any(a.get('source')=='user' or a.get('status') in {'approved','manual_verified','corrected'} for a in doc['annotations']):
                        saved = self.store.regenerate(image_id, doc['revision'], engine)
                        outcome = 'difficult' if not saved['annotations'] or saved.get('automation',{}).get('difficult') else 'completed'
                    elif doc['annotations'] or doc['status'] != 'unreviewed' or doc.get('baseline'):
                        outcome = 'cached'
                    else:
                        saved = self.store.auto(image_id, doc['revision'], engine)
                        outcome = 'difficult' if not saved['annotations'] or saved.get('automation',{}).get('difficult') else 'completed'
                    with self.store.connection(write=True) as db:
                        db.execute('UPDATE annotation_queue SET state=?,regenerate=0,seconds=? WHERE source=?', (outcome, time.perf_counter()-start, source))
                except RevisionConflict:
                    with self.store.connection(write=True) as db:
                        db.execute("UPDATE annotation_queue SET state='cached',error='Concurrent human edit preserved' WHERE source=?", (source,))
                except Exception as error:
                    with self.store.connection(write=True) as db:
                        db.execute("UPDATE annotation_queue SET state='failed',error=?,seconds=? WHERE source=?", (str(error), time.perf_counter()-start, source))
                        if isinstance(error, (RuntimeError, ImportError)):
                            db.execute("UPDATE annotation_worker SET state='failed' WHERE token=?", (token,))
                    if isinstance(error, (RuntimeError, ImportError)):
                        break  # Do not fail 4,000 images for the same unavailable model.
        finally:
            with self.store.connection(write=True) as db:
                db.execute("UPDATE annotation_worker SET state=CASE WHEN state='running' THEN 'interrupted' ELSE state END,pid=NULL,born=NULL,heartbeat=? WHERE token=?", (time.time(), token))
                db.execute("UPDATE annotation_queue SET state='pending' WHERE state='processing'")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', required=True)
    parser.add_argument('--token', required=True)
    args = parser.parse_args()
    BatchQueue(AnnotationStore(args.root)).run(args.token)

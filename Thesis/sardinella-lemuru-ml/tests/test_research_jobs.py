from io import BytesIO
from threading import Event
from time import monotonic, sleep

from src.api.research_jobs import ResearchExportJobs


def wait_for(jobs, job_id, expected):
    deadline = monotonic() + 2
    while monotonic() < deadline:
        status = jobs.status(job_id)
        if status['status'] == expected:
            return status
        sleep(0.01)
    raise AssertionError(f"Expected {expected}, received {status}")


def test_export_reports_completed_work_and_transfers_an_archive_once():
    jobs = ResearchExportJobs()

    def build(report):
        report('Writing evidence', 2, 2)
        return BytesIO(b'archive')

    job_id = jobs.start(build)
    assert wait_for(jobs, job_id, 'ready')['processed_fish'] == 2
    with jobs.take(job_id) as archive:
        assert archive.read() == b'archive'
    jobs.close()


def test_export_cancellation_prevents_download_and_does_not_start_extra_worker():
    jobs = ResearchExportJobs()
    started, release = Event(), Event()

    def build(report):
        started.set()
        assert release.wait(2)
        report('Writing evidence', 1, 2)
        return BytesIO(b'archive')

    job_id = jobs.start(build)
    assert started.wait(2)
    assert jobs.start(build) is None
    try:
        assert jobs.cancel(job_id)['status'] == 'cancelling'
    finally:
        release.set()
    wait_for(jobs, job_id, 'cancelled')
    assert jobs.take(job_id) is None
    jobs.close()

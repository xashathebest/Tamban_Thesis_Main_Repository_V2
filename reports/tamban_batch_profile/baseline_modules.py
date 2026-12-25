"""Reconstruct the audited baseline only in a temporary directory, without checking out files."""
from pathlib import Path
import hashlib
import importlib.util
import importlib.abc
import subprocess
import sys


def restore(target):
    report = Path(__file__).resolve().parent
    # Keep this historical benchmark independent of the later crack screen.
    # These files did not change in the batch experiment and so have no
    # reverse patch here. The earlier live audit also consumes this tree.
    if Path("src/features/crack_structure.py").exists():
        revision = "573facc2a21bae2042858f0a2d52188872f0b94d"
        for rel in ("frontend/app.js", "frontend/provisional.js", "frontend/viewer-features.js",
                    "frontend/viewer-ui.js", "frontend/inspection.js", "src/api/inspection_preview.py", "src/api/live_quality.py",
                    "src/api/live_audit.py", "src/api/image_analysis.py", "src/features/fish_surface.py",
                    "src/features/masked_damage.py",
                    "src/inference/crack_shadow.py", "src/inference/decision_audit.py",
                    "src/inference/experimental_support_policy.py", "src/inference/supporting_feature_fusion.py",
                    "src/inference/yolo_quality_model.py"):
            original = subprocess.check_output(["git", "show", f"{revision}:./{rel}"])
            path = target / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(original.replace(b"\r\n", b"\n"))
    patches = sorted(report.glob("phase*.patch"), reverse=True)
    paths = {line[6:] for patch in patches for line in patch.read_text(encoding="utf8").splitlines()
             if line.startswith("+++ b/")}
    for rel in paths:
        destination = target / rel
        assert destination.resolve().is_relative_to(target.resolve())
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists():
            destination.write_text(Path(rel).read_text(encoding="utf8"), encoding="utf8", newline="\n")
    for patch in patches:
        subprocess.run(["git","apply","--whitespace=nowarn","-R","-p1",str(patch)],cwd=target,check=True)
    expected = {line[66:]:line[:64] for line in (report/"baseline.sha256").read_text().splitlines()}
    for rel in paths:
        if rel in expected:
            raw = (target / rel).read_bytes().replace(b'\r\n', b'\n')
            # An append-only change to an existing mixed-line-ending file retains its exact prefix.
            prefix = b"".join(Path(rel).read_bytes().splitlines(True)[:len(raw.splitlines())])
            variants = [raw, raw.replace(b'\n',b'\r\n')]
            if prefix.replace(b'\r\n', b'\n') == raw:
                variants.append(prefix)
            assert expected[rel] in [hashlib.sha256(x).hexdigest() for x in variants], rel
        else:
            assert not (target / rel).exists(), rel
    return target


def install(target):
    baseline = restore(target)

    class Baseline(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            if not fullname.startswith("src."):
                return None
            rel = Path(*fullname.split(".")).with_suffix(".py")
            original = baseline / rel
            if not original.exists():
                return None
            # Keep production asset paths, except the older scheduling configuration.
            class Source(importlib.abc.Loader):
                def exec_module(self, module):
                    module.__file__ = str(original if fullname=="src.api.live_evidence" else rel.resolve())
                    exec(compile(original.read_bytes(),module.__file__,"exec"),module.__dict__)
            return importlib.util.spec_from_loader(fullname,Source(),origin=str(original))
    sys.meta_path.insert(0,Baseline())


if __name__ == "__main__":
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        restore(Path(tmp))
    print("Baseline restored and source hashes checked, allowing LF/CRLF normalization.")

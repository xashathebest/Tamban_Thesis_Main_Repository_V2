"""Download Meta's gated SAM 3 weights using the user's local HF authentication."""
from pathlib import Path
import argparse
import json


def download(project):
    folder=Path(project)/"models/sam3";folder.mkdir(parents=True,exist_ok=True)
    report={"source":"https://huggingface.co/facebook/sam3","filename":"sam3.pt"}
    try:
        from huggingface_hub import hf_hub_download
        path=hf_hub_download(repo_id="facebook/sam3",filename="sam3.pt",local_dir=str(folder))
        from src.api.annotation_datasets import sha256
        report.update(status="downloaded",path=str(path),sha256=sha256(path),inference_validated=False)
    except Exception as exc:
        gated=type(exc).__name__ in {"GatedRepoError","RepositoryNotFoundError"}
        report.update(status="access_required" if gated else "failed",error_type=type(exc).__name__,
            message="Request access at the official Meta repository and authenticate locally with hf auth login. Do not put tokens into annotation files." if gated else "Download did not complete. Check the error type, network connection and local authentication, then retry.")
    (folder/"download_status.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",type=Path,default=Path(__file__).resolve().parents[2])
    args=parser.parse_args();print(json.dumps(download(args.project),indent=2))

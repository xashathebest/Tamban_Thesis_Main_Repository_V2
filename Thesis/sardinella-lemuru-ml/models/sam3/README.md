# Official SAM 3 checkpoint

Requested source: [Meta SAM 3 on Hugging Face](https://huggingface.co/facebook/sam3).
The initial official download returned `GatedRepoError` / HTTP 401. The account
must receive access and authenticate locally; no token belongs in this repository.

From the project directory, after access approval:

```powershell
hf auth login
& .venv/Scripts/python.exe -m src.evaluation.download_sam3_checkpoint
```

This downloads `sam3.pt` here using the installed Hugging Face client. The installed
Ultralytics 8.4.142 already provides its SAM 3 interactive predictor. The separate
`sam3` Python package is not required by this integration.

The workspace labels checkpoint presence separately from successful inference.
Smart segmentation previews must run successfully before SAM 3 is considered
inference-validated. SAM 3 uses CPU by default to avoid assuming its backbone fits
alongside inspection models on the RTX 2050's 4 GB GPU. Its actual memory and
latency remain unmeasured until the checkpoint becomes accessible.

MobileSAM is a separately named, explicit experimental alternative; selecting it
does not initialize SAM 3 or certify anatomy/grade predictions.

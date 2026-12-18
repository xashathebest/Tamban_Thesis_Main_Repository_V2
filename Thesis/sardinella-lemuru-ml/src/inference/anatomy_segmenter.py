"""Research-only grade-independent segmentation. No quality or absence output."""
import cv2
import numpy as np

CLASSES = ("background", "Head", "Body", "Tail")
SIZE = (384, 224)


def network():
    from torch import nn
    from torchvision.models import efficientnet_v2_s
    # ImageNet transfer at stride 8. Keep only the early blocks for inference.
    encoder = efficientnet_v2_s(weights=None).features[:4]
    decoder = nn.Sequential(
        nn.Conv2d(64, 64, 3, padding=1, bias=False), nn.BatchNorm2d(64), nn.SiLU(),
        nn.Conv2d(64, 48, 3, padding=1, bias=False), nn.BatchNorm2d(48), nn.SiLU(),
        nn.Conv2d(48, len(CLASSES), 1),
    )
    return nn.Sequential(encoder, decoder)


def normalize(images, device):
    import torch
    rgb = torch.from_numpy(np.ascontiguousarray(images[..., ::-1])).to(device).float() / 255
    return ((rgb - rgb.new_tensor([.485, .456, .406])) /
            rgb.new_tensor([.229, .224, .225])).permute(0, 3, 1, 2)


class AnatomySegmenter:
    """Explicit offline injection only. Never auto-load a research checkpoint."""

    def __init__(self, checkpoint, device="cpu"):
        import torch
        self.device = device
        data = torch.load(checkpoint, map_location="cpu", weights_only=True)
        if tuple(data["classes"]) != CLASSES or data["version"] != 1:
            raise ValueError("Incompatible anatomy model")
        self.model = network()
        self.model.load_state_dict(data["weights"])
        self.model.eval().to(device)

    def predict(self, image):
        import torch
        with torch.inference_mode():
            batch = cv2.resize(image, SIZE, interpolation=cv2.INTER_AREA)[None]
            logits = self.model(normalize(batch, self.device))
            logits = torch.nn.functional.interpolate(logits, image.shape[:2], mode="bilinear", align_corners=False)
            return logits.argmax(1)[0].byte().cpu().numpy()


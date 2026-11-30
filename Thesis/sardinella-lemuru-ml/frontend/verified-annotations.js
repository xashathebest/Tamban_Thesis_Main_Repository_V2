/* Download the canonical, fully verified snapshot shared by both review screens. */
((root) => {
  "use strict";
  async function download(packageImages = false, requester = fetch) {
    const response = await requester("/api/annotations/verified/export", {
      method: "POST", credentials: "same-origin", cache: "no-store",
      headers: {"Content-Type": "application/json"}, body: JSON.stringify({package: packageImages})
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === "string" ? data.detail : `Export failed (${response.status}).`);
    }
    let blob, imageCount = null, annotationCount = null;
    if (packageImages) {
      blob = await response.blob();
      const signature = new Uint8Array(await blob.slice(0, 4).arrayBuffer());
      if (signature[0] !== 80 || signature[1] !== 75) throw new Error("The server did not return a valid dataset ZIP.");
    } else {
      const data = await response.json();
      if (data.info?.verified_only !== true || !Array.isArray(data.images) || !data.images.length || !Array.isArray(data.annotations) || !data.annotations.length || !Array.isArray(data.categories)
          || data.images.some(item => !["approved", "manual_verified"].includes(item.review_status)) || data.annotations.some(item => !["approved", "manual_verified"].includes(item.review_status))) {
        throw new Error("The server did not return verified COCO annotations. No file was downloaded.");
      }
      imageCount = data.images.length; annotationCount = data.annotations.length;
      blob = new Blob([JSON.stringify(data, null, 2)], {type: "application/json"});
    }
    const filename = response.headers.get("content-disposition")?.match(/filename="?([^";]+)/)?.[1] || `verified-annotations.coco.${packageImages ? "zip" : "json"}`;
    const url = URL.createObjectURL(blob), link = document.createElement("a");
    link.href = url; link.download = filename; document.body.append(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    return {filename, imageCount, annotationCount};
  }
  const api = {download};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.VerifiedAnnotations = api;
})(typeof window !== "undefined" ? window : globalThis);

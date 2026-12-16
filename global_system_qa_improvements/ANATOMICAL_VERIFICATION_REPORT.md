# Anatomical verification

Head and Body have separate primary detection and physical presence records. Presence details include reliably present, reviewed presence with unavailable quality, physically missing, temporarily undetected, ambiguous ownership, occluded, outside the frame and insufficient evidence. The export retains the reason and source. Tail detection remains separately visible and is optional in the active policy.

A source-bound expert record verifies anatomy using acquisition ID, full pixel digest, fish ID, frame ID and flags for independent review, visibility and ownership. Contradictory verified records produce a hold. A recognized absence can be used while Model 2 is unavailable, provided the source still passes the same checks. Numeric confidence on the regional model remains intact as audit evidence when overruled.

The full-frame path reuses native segmentation and can retry a missing Head or Body with the same checkpoint on a tightly isolated crop. It rejects uncertain foreign overlap, synthetic padding and off-axis Head candidates. Retries are bounded to two per realtime live frame with a per-track cooldown, and four per research frame. The underlying silhouette remains diagnostic unless its own independent rejection checks pass.

Live pooling collects distinct, eligible regional observations. Each region used through pooled recovery must meet the minimum observation count. The most recent geometry stays bound to its frame. An inference outage or identity conflict requires fresh evidence. A missed detection can recover from reliable history only within the active window and in the absence of new ownership or visibility blockers.

The original ZIP has no verified anatomical completeness benchmark. The headless, bodyless, clipping and contested-parent software cases test decision routing and identity guards. They do not establish anatomical verification accuracy on a conveyor.

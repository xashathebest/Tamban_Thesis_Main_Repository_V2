# Architecture before and after

The same Model 1, Model 2, MobileSAM, and SQLite components remain in use. Positions in the pipeline with changed behavior are shown below.

```mermaid
flowchart TD
    A[Camera or media source] --> B[Model 1 and fish identity]
    B --> C{Direct Model 1 rejection}
    C -->|Confirmed| H[Reject and preserve source]
    C -->|Continue| D[Model 2 anatomy and constrained ownership]
    D --> E[Selective native-mask and crop recovery]
    E --> F{Independent anatomical rejection}
    F -->|Confirmed| H
    F -->|Continue| G[Anatomical support and eligible feature fusion]
    G --> I[Evidence, support, and margin thresholds]
    H --> J[Track decision and exactly-once crossing record]
    I --> J
    J --> K[Dashboard, history, and durable exports]
```

Before: the live camera already used a latest-frame queue, adaptive MobileSAM sampling, and asynchronous record persistence. Detailed feature diagnostics still ran on every eligible SAM observation, and a physical rejection with no numeric score failed the generic track lock.

After: the live runtime can defer diagnostics that are outside the active grading policy. The ownership and integrity paths continue to issue current-frame evidence. Complete anatomical absence uses its own live observation gate. Saved history retains the original automated decision independently of the human and learning layers.

| Live profile | Measurement and scheduling behavior |
|---|---|
| `FISH_LIVE_PERFORMANCE_PROFILE=realtime` | Default. Uses the latest-frame queue, adaptive SAM, and bounded crop retries. Defers optional detail when baseline or validated fusion has no usable feature calibration. Experimental scoring and eligible validated scoring still request their measurement paths. |
| `FISH_LIVE_PERFORMANCE_PROFILE=research` | Keeps full measurements and runs SAM on scheduled Model 2 observations without the realtime adaptive gate. Useful for detailed capture and debugging where latency is acceptable. |

Still-image analysis keeps detailed diagnostics. The optional live deferral is visible as `measurement_execution.optional_measurements_deferred`. Measurement differences are explicit, and the shared anatomical acceptance and grading thresholds remain the same.

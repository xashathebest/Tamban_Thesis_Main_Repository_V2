# Paired replay distributions

A is the audited baseline. B includes only the retained experiments. Each column uses its own sample distribution. IQR is the 75th minus the 25th percentile. The maximum throughput is the fastest run. A long latency tail is easier to see in the maximum duration.

## Time and throughput

Each batch is counted once, regardless of the number of selected fish. Paced verdicts use detection to first final event. A track without a final event has no latency in this table.

| Mode | Metric | Arm | n | Median | IQR | P90 | Max |
|---|---:|---:|---:|---:|---:|---:|---:|
| single | Batch ms | A | 8 | 426.667 | 706.161 | 1172.786 | 1259.859 |
| single | Batch ms | B | 8 | 363.773 | 379.264 | 659.905 | 748.658 |
| single | FPS through drain | A | 4 | 4.399 | 2.073 | 6.131 | 6.516 |
| single | FPS through drain | B | 4 | 6.837 | 0.855 | 7.248 | 7.311 |
| fixed | Batch ms | A | 32 | 1088.911 | 873.801 | 1864.541 | 2481.364 |
| fixed | Batch ms | B | 32 | 899.380 | 620.915 | 1492.261 | 1660.056 |
| fixed | FPS through drain | A | 4 | 1.485 | 0.385 | 1.802 | 1.887 |
| fixed | FPS through drain | B | 4 | 1.772 | 0.167 | 1.988 | 2.057 |
| dense | Batch ms | A | 8 | 2281.304 | 699.371 | 3039.999 | 3161.519 |
| dense | Batch ms | B | 8 | 1904.278 | 190.869 | 2232.315 | 2382.238 |
| dense | FPS through drain | A | 4 | 0.775 | 0.172 | 0.915 | 0.948 |
| dense | FPS through drain | B | 4 | 0.927 | 0.188 | 1.026 | 1.033 |
| paced | Batch ms | A | 11 | 2861.844 | 1304.379 | 4373.068 | 4632.594 |
| paced | Batch ms | B | 18 | 1648.693 | 1102.182 | 2916.546 | 3282.895 |
| paced | FPS through drain | A | 4 | 6.037 | 0.359 | 6.469 | 6.617 |
| paced | FPS through drain | B | 4 | 6.327 | 0.308 | 6.427 | 6.439 |
| paced | Verdict s | A | 11 | 7.251 | 2.802 | 8.747 | 8.788 |
| paced | Verdict s | B | 15 | 5.708 | 2.478 | 6.977 | 9.471 |
| paced | Run median verdict s | A | 4 | 7.161 | 2.330 | 8.616 | 8.768 |
| paced | Run median verdict s | B | 4 | 5.507 | 0.799 | 6.392 | 6.680 |
| paced | Feed FPS | A | 4 | 8.038 | 0.078 | 8.051 | 8.056 |
| paced | Feed FPS | B | 4 | 7.849 | 0.157 | 7.982 | 8.012 |
| paced | Records/s through drain | A | 4 | 0.248 | 0.144 | 0.361 | 0.383 |
| paced | Records/s through drain | B | 4 | 0.371 | 0.054 | 0.397 | 0.400 |
| paced | Elapsed s | A | 4 | 10.603 | 0.617 | 11.079 | 11.217 |
| paced | Elapsed s | B | 4 | 10.116 | 0.526 | 11.028 | 11.371 |
| paced | Worker busy fraction | A | 4 | 0.766 | 0.015 | 0.771 | 0.771 |
| paced | Worker busy fraction | B | 4 | 0.793 | 0.036 | 0.809 | 0.809 |
| paced | Run median submission wait ms | A | 4 | 15.687 | 26.530 | 29.790 | 30.313 |
| paced | Run median submission wait ms | B | 4 | 1.468 | 1.048 | 2.072 | 2.123 |
| paced | Optional batch ms | A | 10 | 1342.125 | 288.119 | 1634.616 | 1981.650 |
| paced | Optional batch ms | B | 14 | 1128.184 | 413.929 | 1598.672 | 1965.292 |
| paced | Damage per optional batch ms | A | 10 | 1203.976 | 114.902 | 1497.310 | 1847.116 |
| paced | Damage per optional batch ms | B | 14 | 1049.257 | 448.005 | 1472.668 | 1832.381 |
| paced | DB service s per run | A | 4 | 1.472 | 0.144 | 1.650 | 1.726 |
| paced | DB service s per run | B | 4 | 1.608 | 0.330 | 1.801 | 1.834 |
| paced | Quality and DB overlap s | A | 4 | 0.121 | 0.299 | 0.404 | 0.474 |
| paced | Quality and DB overlap s | B | 4 | 0.507 | 0.361 | 0.713 | 0.727 |
| paced | Quality and diagnostic overlap s | A | 4 | 2.229 | 0.926 | 2.846 | 2.955 |
| paced | Quality and diagnostic overlap s | B | 4 | 2.998 | 0.402 | 3.311 | 3.380 |
| paced | Process CPU % across cores | A | 4 | 244.416 | 79.994 | 306.806 | 319.866 |
| paced | Process CPU % across cores | B | 4 | 317.290 | 37.527 | 349.214 | 356.240 |
| paced | Peak PyTorch bytes | A | 4 | 645162240.000 | 11315328.000 | 661030656.000 | 666364416.000 |
| paced | Peak PyTorch bytes | B | 4 | 660806144.000 | 15928576.000 | 669654630.400 | 670924288.000 |

## Batch composition

The adaptive policy can select a geometry-only frame. Backend and fish count are two separate groupings of the same batches. The count is the number selected for grading.

| Mode | Arm | Batch grouping in ms | n | Median | IQR | P90 | Max |
|---|---:|---:|---:|---:|---:|---:|---:|
| single | A | geometry_only | 4 | 196.474 | 13.146 | 217.436 | 225.110 |
| single | A | mobilesam_experimental | 4 | 981.265 | 389.215 | 1222.542 | 1259.859 |
| single | A | 1 selected | 8 | 426.667 | 706.161 | 1172.786 | 1259.859 |
| single | B | geometry_only | 4 | 188.003 | 4.095 | 189.950 | 190.086 |
| single | B | mobilesam_experimental | 4 | 586.010 | 106.587 | 710.621 | 748.658 |
| single | B | 1 selected | 8 | 363.773 | 379.264 | 659.905 | 748.658 |
| fixed | A | geometry_only | 8 | 376.726 | 75.201 | 503.346 | 669.107 |
| fixed | A | mobilesam_experimental | 24 | 1372.449 | 654.255 | 1901.089 | 2481.364 |
| fixed | A | 1 selected | 4 | 1006.929 | 214.279 | 1273.224 | 1369.527 |
| fixed | A | 2 selected | 4 | 357.574 | 23.841 | 407.711 | 427.805 |
| fixed | A | 3 selected | 8 | 1173.550 | 571.229 | 1982.641 | 2137.006 |
| fixed | A | 4 selected | 16 | 1447.839 | 765.910 | 1862.046 | 2481.364 |
| fixed | B | geometry_only | 8 | 362.404 | 34.740 | 392.634 | 405.034 |
| fixed | B | mobilesam_experimental | 24 | 1004.126 | 526.286 | 1546.155 | 1660.056 |
| fixed | B | 1 selected | 4 | 897.168 | 128.568 | 1011.052 | 1039.365 |
| fixed | B | 2 selected | 4 | 356.791 | 23.479 | 362.818 | 363.440 |
| fixed | B | 3 selected | 8 | 925.534 | 181.968 | 1173.107 | 1287.022 |
| fixed | B | 4 selected | 16 | 1126.363 | 763.716 | 1603.343 | 1660.056 |
| dense | A | mobilesam_experimental | 8 | 2281.304 | 699.371 | 3039.999 | 3161.519 |
| dense | A | 8 selected | 8 | 2281.304 | 699.371 | 3039.999 | 3161.519 |
| dense | B | mobilesam_experimental | 8 | 1904.278 | 190.869 | 2232.315 | 2382.238 |
| dense | B | 8 selected | 8 | 1904.278 | 190.869 | 2232.315 | 2382.238 |
| paced | A | geometry_only | 1 | 553.734 | 0.000 | 553.734 | 553.734 |
| paced | A | mobilesam_experimental | 10 | 3094.547 | 989.864 | 4399.021 | 4632.594 |
| paced | A | 4 selected | 4 | 2607.872 | 1665.714 | 3600.095 | 3698.897 |
| paced | A | 5 selected | 1 | 553.734 | 0.000 | 553.734 | 553.734 |
| paced | A | 6 selected | 1 | 3327.250 | 0.000 | 3327.250 | 3327.250 |
| paced | A | 7 selected | 3 | 2666.271 | 124.168 | 2822.729 | 2861.844 |
| paced | A | 8 selected | 2 | 4502.831 | 129.763 | 4606.642 | 4632.594 |
| paced | B | geometry_only | 4 | 587.215 | 29.788 | 600.286 | 602.334 |
| paced | B | mobilesam_experimental | 14 | 2217.381 | 1120.081 | 2952.320 | 3282.895 |
| paced | B | 4 selected | 7 | 1414.435 | 582.397 | 1601.401 | 1631.959 |
| paced | B | 5 selected | 3 | 595.508 | 543.252 | 1451.444 | 1665.428 |
| paced | B | 6 selected | 2 | 3032.233 | 250.661 | 3232.762 | 3282.895 |
| paced | B | 7 selected | 6 | 2394.881 | 539.285 | 2934.433 | 2979.151 |

## Critical path of the quality worker

Each entry is milliseconds per shared batch, including zero when a stage did not run. Arithmetic means within each arm add to mean elapsed time, subject to rounding. Full and recovery inference include their own nested work. Other groups use exclusive wall time. The residual includes host coordination and unclassified scopes.

| Paced stage | Arm | Mean | n | Median | IQR | P90 | Max |
|---|---:|---:|---:|---:|---:|---:|---:|
| sam_encode | A | 121.74 | 11 | 122.998 | 55.283 | 170.064 | 183.356 |
| sam_encode | B | 47.37 | 18 | 58.251 | 43.764 | 79.944 | 89.269 |
| sam_decode | A | 235.07 | 11 | 270.871 | 238.108 | 396.890 | 429.346 |
| sam_decode | B | 195.37 | 18 | 174.980 | 201.155 | 382.148 | 446.536 |
| mask_ownership | A | 42.79 | 11 | 42.079 | 33.902 | 68.875 | 86.094 |
| mask_ownership | B | 29.04 | 18 | 23.949 | 38.118 | 58.843 | 72.546 |
| refinement | A | 30.24 | 11 | 32.407 | 16.015 | 46.314 | 46.858 |
| refinement | B | 18.95 | 18 | 18.685 | 6.723 | 38.496 | 42.945 |
| association | A | 25.54 | 11 | 22.543 | 23.069 | 39.668 | 54.809 |
| association | B | 19.96 | 18 | 20.186 | 16.386 | 37.629 | 41.491 |
| gpu_budget | A | 164.94 | 11 | 129.232 | 137.944 | 362.931 | 400.374 |
| gpu_budget | B | 0.14 | 18 | 0.117 | 0.103 | 0.323 | 0.389 |
| head_verification | A | 364.70 | 11 | 356.793 | 218.752 | 510.739 | 671.832 |
| head_verification | B | 181.25 | 18 | 199.608 | 92.998 | 315.366 | 423.929 |
| geometry | A | 208.65 | 11 | 221.634 | 112.557 | 338.980 | 381.171 |
| geometry | B | 141.19 | 18 | 120.687 | 122.272 | 262.978 | 393.957 |
| color | A | 113.22 | 11 | 109.159 | 50.710 | 157.069 | 235.233 |
| color | B | 88.30 | 18 | 88.241 | 80.121 | 148.740 | 186.937 |
| texture | A | 12.64 | 11 | 13.340 | 9.767 | 19.893 | 21.358 |
| texture | B | 8.09 | 18 | 7.807 | 7.808 | 14.719 | 19.466 |
| normalization | A | 36.83 | 11 | 37.741 | 22.340 | 54.451 | 72.709 |
| normalization | B | 22.77 | 18 | 25.268 | 15.006 | 37.052 | 45.187 |
| crack | A | 20.60 | 11 | 19.840 | 20.793 | 37.542 | 39.440 |
| crack | B | 10.50 | 18 | 11.292 | 7.730 | 18.311 | 24.456 |
| supporting_fusion | A | 14.91 | 11 | 13.635 | 3.826 | 26.208 | 27.522 |
| supporting_fusion | B | 10.88 | 18 | 10.760 | 6.509 | 14.723 | 18.323 |
| grade_policy | A | 14.90 | 11 | 11.205 | 6.540 | 25.628 | 33.636 |
| grade_policy | B | 10.34 | 18 | 9.861 | 5.155 | 16.323 | 17.689 |
| inline_surface | A | 0.36 | 11 | 0.000 | 0.000 | 0.000 | 3.980 |
| inline_surface | B | 0.62 | 18 | 0.000 | 0.000 | 2.265 | 4.252 |
| mask_setup | A | 45.80 | 11 | 24.643 | 20.668 | 42.894 | 256.409 |
| mask_setup | B | 16.16 | 18 | 16.253 | 14.565 | 27.562 | 31.748 |
| retry_screen | A | 16.64 | 11 | 12.038 | 21.883 | 29.096 | 42.439 |
| retry_screen | B | 7.34 | 18 | 7.378 | 3.693 | 15.237 | 19.848 |
| model2_full | A | 597.42 | 11 | 559.244 | 218.590 | 873.849 | 1270.606 |
| model2_full | B | 446.21 | 18 | 479.101 | 154.599 | 558.490 | 601.840 |
| model2_recovery | A | 656.49 | 11 | 715.292 | 339.073 | 901.888 | 1061.879 |
| model2_recovery | B | 453.62 | 18 | 500.020 | 263.589 | 891.262 | 1055.707 |
| other_host | A | 144.65 | 11 | 144.485 | 66.984 | 237.793 | 331.202 |
| other_host | B | 103.27 | 18 | 101.336 | 98.312 | 172.773 | 232.280 |

## Paced session timeline

These columns partition each run. Feed includes cadence waits, detection and result delivery. Remaining waits start after the previous phase returns. Concurrent work completed before a wait starts is absent from that wait. Every timestamp is in seconds.

| Run | Feed | Quality | Optional | Retire | DB | Total | Source frames | Record IDs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A1 | 7.962 | 0.484 | 0.893 | 0.166 | 0.944 | 10.449 | 1, 16, 40 | 1, 2, 8, 10 |
| A2 | 7.945 | 0.951 | 1.168 | 0.413 | 0.740 | 11.217 | 1, 33 | 1, 2 |
| A3 | 7.962 | 0.418 | 1.487 | 0.346 | 0.545 | 10.757 | 1, 31 | 1, 2 |
| A4 | 8.260 | 0.010 | 0.523 | 0.074 | 0.806 | 9.672 | 1, 14, 36, 59 | 1, 8, 10 |
| B1 | 8.255 | 0.517 | 0.479 | 0.072 | 0.616 | 9.940 | 1, 14, 39, 64 | 1, 8, 10 |
| B2 | 8.090 | 1.410 | 1.045 | 0.106 | 0.720 | 11.371 | 1, 14, 33, 55, 61 | 1, 2, 8, 10 |
| B3 | 8.218 | 0.225 | 0.476 | 0.192 | 0.893 | 10.004 | 1, 15, 34, 62 | 1, 2, 8, 10 |
| B4 | 7.988 | 1.165 | 0.491 | 0.115 | 0.470 | 10.228 | 1, 13, 32, 56, 63 | 1, 2, 8, 10 |

## Transfer and synchronization probe

The seven controlled batches per arm use explicit CUDA barriers in the adapter. These are observed host calls. Waiting on earlier GPU work may be charged to a copy or a fence. Framework-internal transfers are outside the Python hooks. Times per batch exclude nested probes. Counts are totals for the seven batches.

| Arm | Scope in ms | Calls | n | Median | IQR | P90 | Max |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | cuda_explicit_fence | 272 | 7 | 22.642 | 5.426 | 28.095 | 30.666 |
| A | tensor_to_cpu | 160 | 7 | 3.648 | 2.674 | 5.278 | 5.710 |
| A | tensor_to_gpu | 31 | 7 | 36.628 | 39.438 | 50.755 | 53.316 |
| A | sam_encoder | 6 | 7 | 55.288 | 27.901 | 96.520 | 107.880 |
| A | sam_decode | 39 | 7 | 236.825 | 291.763 | 416.498 | 418.871 |
| B | cuda_explicit_fence | 272 | 7 | 67.130 | 39.012 | 135.509 | 213.394 |
| B | tensor_to_cpu | 160 | 7 | 4.493 | 2.521 | 5.157 | 5.391 |
| B | tensor_to_gpu | 25 | 7 | 2.480 | 0.697 | 9.110 | 18.261 |
| B | sam_encoder | 6 | 7 | 55.613 | 39.129 | 87.999 | 91.896 |
| B | sam_decode | 39 | 7 | 337.598 | 287.714 | 372.374 | 377.875 |

| Arm | Model 2 | Adapter timing in ms | n | Median | IQR | P90 | Max |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | full | preprocess | 7 | 5.898 | 4.901 | 13.741 | 15.609 |
| A | full | inference | 7 | 374.234 | 59.567 | 483.571 | 578.056 |
| A | full | postprocess | 7 | 5.692 | 2.812 | 7.407 | 7.461 |
| A | full | mask_projection | 7 | 95.906 | 58.556 | 218.271 | 390.843 |
| A | retry | preprocess | 12 | 2.457 | 0.812 | 4.926 | 5.151 |
| A | retry | inference | 12 | 272.517 | 71.488 | 484.756 | 631.973 |
| A | retry | postprocess | 12 | 0.956 | 0.354 | 1.716 | 2.947 |
| A | retry | mask_projection | 12 | 1.584 | 0.859 | 2.650 | 7.417 |
| B | full | preprocess | 7 | 5.009 | 0.899 | 33.547 | 76.065 |
| B | full | inference | 7 | 352.923 | 70.928 | 468.902 | 499.578 |
| B | full | postprocess | 7 | 4.047 | 2.112 | 5.652 | 5.772 |
| B | full | mask_projection | 7 | 68.016 | 51.105 | 93.255 | 95.662 |
| B | retry | preprocess | 12 | 2.405 | 0.741 | 5.402 | 50.665 |
| B | retry | inference | 12 | 300.325 | 93.150 | 431.171 | 551.229 |
| B | retry | postprocess | 12 | 1.079 | 0.560 | 2.221 | 32.142 |
| B | retry | mask_projection | 12 | 1.934 | 0.519 | 2.667 | 4.455 |

## Sampled device conditions

Samples were requested every 500 ms. The GPU counter covers the device. Short kernels and contention between processes cannot be resolved from these samples.

| Paced sensor | Arm | n | Median | IQR | P90 | Max |
|---|---:|---:|---:|---:|---:|---:|
| gpu_pct | A | 79 | 6.000 | 45.000 | 71.200 | 90.000 |
| gpu_c | A | 79 | 60.000 | 2.000 | 62.000 | 64.000 |
| gpu_mhz | A | 79 | 1717.000 | 0.000 | 1717.000 | 1717.000 |
| available_ram_mib | A | 79 | 19.000 | 302.500 | 2222.800 | 2312.000 |
| gpu_pct | B | 79 | 7.000 | 46.500 | 89.200 | 100.000 |
| gpu_c | B | 79 | 61.000 | 2.000 | 63.000 | 63.000 |
| gpu_mhz | B | 79 | 1717.000 | 0.000 | 1717.000 | 1717.000 |
| available_ram_mib | B | 79 | 1137.000 | 500.500 | 2781.200 | 2795.000 |

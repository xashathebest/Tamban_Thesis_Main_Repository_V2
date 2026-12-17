# Remaining limitations

- The ten-fish sample has no verified grades, Head labels, or defect masks. It supports latency, grade coverage, parity, and provenance checks. Accuracy, precision, recall, false acceptance, false rejection, and defect accuracy need independent annotations.
- The initial validated-only replay withheld size, crack, color, and texture from weighted grading because the recorded calibrations did not pass their approval gates. The current assisted mode can use provisional feature evidence. Independent field accuracy remains unverified. [Current grading policy](../Thesis/sardinella-lemuru-ml/docs/system_updates.md)
- Five fish in the replay still needed review after the available recovery. Additional source-bound views or region annotations are needed to determine their actual anatomy and grade.
- CPU replays cover 2048 × 1152 and 3840 × 2160 photos. Full Evidence remains expensive on crowded 4K inputs. A larger timing series, GPU memory measurement, browser timing study, and physical conveyor benchmark remain outstanding.
- Complete ZIP detail depends on which evidence the original run retained. Use Full Evidence when raw masks and derived pixel artifacts will be needed later.

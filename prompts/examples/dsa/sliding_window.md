## Intuition
A sliding window tracks a contiguous subarray by expanding the right edge and shrinking the left edge whenever a constraint breaks. {f1}

## Dry Run
| Step | left | right | Window Sum | Action |
|---|---|---|---|---|
| 1 | 0 | 0 | 2 | expand right |
| 2 | 0 | 1 | 5 | record max |
| 3 | 1 | 2 | 4 | shrink left |

## Complexity
| Case | Time | Space |
|---|---|---|
| Worst | O(n) | O(1) |

Here n = number of elements in the array. {f2}

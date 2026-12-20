## Intuition
Two pointers maintain a left and right index that move monotonically toward each other or in the same direction to avoid nested loops. {f1}

## When To Use It
- If you need pairs in a sorted array matching a sum, think converging pointers. {f2}
- If you remove duplicates in place, think slow and fast pointers. {f2}

## Complexity
| Case | Time | Space |
|---|---|---|
| Best | O(n) | O(1) |
| Worst | O(n) | O(1) |

Here n = array length. {f3}

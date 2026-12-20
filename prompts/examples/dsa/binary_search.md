## Intuition
Binary search halves a sorted search space after every comparison. Instead of scanning linearly, it checks the middle index and discards the impossible half. {f1}

## When To Use It
- If the input array is sorted, think binary search. {f2}
- If a boolean predicate flips from false to true once across a range, think binary search on answer. {f2}

## Code
```python
def binary_search(nums, target):
    lo, hi = 0, len(nums) - 1
    while lo <= hi:
        mid = lo + (hi - lo) // 2
        if nums[mid] == target:
            return mid
        if nums[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1
```

## Complexity
| Case | Time | Space |
|---|---|---|
| Best | O(1) | O(1) |
| Average | O(log n) | O(1) |
| Worst | O(log n) | O(1) |

Here n = number of elements in `nums`. {f3}

::: remember
Use `lo + (hi - lo) // 2` and test 1-element and empty arrays. {f4}
:::

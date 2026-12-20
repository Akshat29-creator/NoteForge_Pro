## Capacity Estimation
- 1,000,000 req/day / 86,400 s/day = 11.57 req/s average {f1}
- Peak factor 3x: 11.57 x 3 = 34.7 req/s peak {f1}

## Trade-offs
| Algorithm | Benefit | Cost |
|---|---|---|
| Token bucket | Allows short bursts | Extra counter memory |
| Fixed window | Simple implementation | Boundary traffic spike |

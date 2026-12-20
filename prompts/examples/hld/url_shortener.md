## Requirements
- Functional: shorten URLs and redirect via short code. {f1}
- Non-functional: low redirect latency and high read availability. {f1}

## Architecture
```mermaid
flowchart LR
  Client --> LB["Load Balancer"]
  LB --> API["URL Service"]
  API --> Cache["Redis Cache"]
  API --> DB["Primary DB"]
```

## Trade-offs
| Option | Benefit | Cost | When to Choose |
|---|---|---|---|
| Read-through cache | Sub-ms hot reads | Cache invalidation logic | Read-heavy traffic |
| Sharded DB | Horizontal write scale | Cross-shard joins | High write volume |

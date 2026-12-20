## Component Deep Dives
- Load balancer distributes traffic across stateless API servers using round robin or least connections. {f1}
- Active health checks pull unhealthy nodes out of rotation automatically. {f1}

## Failure Modes and Bottlenecks
- Single load balancer creates a single point of failure without active-passive failover. {f2}

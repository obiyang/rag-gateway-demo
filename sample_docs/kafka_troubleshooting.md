# Kafka Troubleshooting

## Consumer Lag

Consumer lag increases when producers write faster than consumers can process
messages. It can also increase when a consumer instance is unhealthy, partition
assignment is imbalanced, or downstream dependencies slow message handling.

## What To Do When Lag Increases

First, confirm whether lag is increasing across all partitions or only a subset.
If only a subset is affected, inspect partition assignment and look for a stuck
consumer. If all partitions are affected, check downstream database latency,
external API latency, and recent deployment changes.

Recommended actions:

1. Check consumer group status and partition assignment.
2. Inspect error logs for retries, poison messages, or serialization failures.
3. Scale consumers horizontally if partitions are available.
4. Pause non-critical producers if downstream systems are saturated.
5. Open an incident if lag threatens the message processing SLO.

## Rebalancing

Kafka rebalancing is expected during deployments, but repeated rebalances can keep
consumer lag elevated. Use static membership for long-running consumers and avoid
rolling every consumer instance at the same time.


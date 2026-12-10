# Load Balancing

Domain: resilient

## Elastic Load Balancing

An Application Load Balancer (ALB) works at layer 7: it understands HTTP and HTTPS, routes by host, path, header or
query string to target groups, and terminates TLS. A Network Load Balancer (NLB) works at layer 4 (TCP, UDP, TLS):
very high throughput, low latency, a static IP per AZ, and it preserves the client's source IP. A Classic Load
Balancer (CLB) is the previous generation; choose an ALB or NLB for anything new.

Path-based or host-based routing, or WebSockets with HTTP features: ALB. Millions of requests per second, a static IP
or Elastic IP, or non-HTTP protocols: NLB. Put the load balancer across at least two AZs for availability, and pair it
with an Auto Scaling group whose health check type is ELB so unhealthy instances are replaced. Sticky sessions keep a
client on one target but work against even load spreading.

## Target Groups and Health Checks

ALBs and NLBs send traffic to target groups: instances, IP addresses or Lambda functions (ALB only). Each target
group runs health checks and only routes to healthy targets. A target that fails its checks is taken out of service
until it passes again, which is the basis of a self-healing design behind an Auto Scaling group.

## This Cluster

Kubernetes Services of type `LoadBalancer` get an AWS load balancer. The AWS Load Balancer Controller
(`platform/aws-load-balancer-controller-up.sh`) creates internet-facing NLBs for the pod inspector, the AWS assist UI
and the LiteLLM admin UI in the dev profile, each tagged `kubernetes.io/service-name = <namespace>/<name>`. That tag
is how the diagram draws the line from a load balancer to its Service. The FlixTube `video-streaming` Service is the
in-tree kind, which gets a Classic Load Balancer. A load balancer bills by the hour even when idle, which is why the
destroy job sweeps any that are left behind (`platform/sweep-service-nlb.sh`).

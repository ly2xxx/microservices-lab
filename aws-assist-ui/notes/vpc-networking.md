# VPC Networking

Domain: secure

## VPC and Subnets

A Virtual Private Cloud (VPC) is your own isolated network in one AWS Region, defined by an IPv4 CIDR block such as
`172.31.0.0/16`. Every account has a default VPC in each Region, with one default subnet per Availability Zone (AZ).
Resources you launch get private IP addresses from the subnet they are in.

A subnet lives in exactly one AZ. A subnet is *public* when its route table sends `0.0.0.0/0` to an internet
gateway (IGW), and *private* when it does not. An instance in a public subnet needs a public IPv4 address (or an
Elastic IP) to be reached from, or to reach, the internet. Instances in private subnets reach the internet through a
NAT gateway that sits in a public subnet; nothing on the internet can start a connection to them.

## Route Tables and NAT Gateways

Each subnet is associated with one route table; the most specific matching route wins. A NAT gateway is created in a
public subnet in one AZ and translates outbound traffic from private subnets in that AZ; for high availability, put
one NAT gateway in each AZ and route each private subnet to the one in its own AZ.

Pick private subnets plus a NAT gateway (one per AZ for high availability) when instances must not be reachable but
still need outbound internet. Use VPC endpoints (gateway endpoints for S3 and DynamoDB, interface endpoints for most
other services) to reach AWS services without the internet, which also removes NAT data charges for that traffic.

## Security Groups and Network ACLs

Security groups are stateful firewalls attached to network interfaces: you allow inbound and outbound traffic, and
return traffic is allowed automatically. Network ACLs are stateless and apply to a whole subnet, with numbered allow
and deny rules evaluated in order. A common exam trap: a security group can only allow, it cannot deny; to block one
address you need a network ACL (or AWS WAF in front of an application).

## This Cluster

The lab uses the default VPC and only its public default subnets (`terraform/network.tf`). The EKS nodes therefore
get public IPs and reach ECR, S3 and ollama.com directly through the internet gateway, so there is no NAT gateway.
That saves a NAT gateway's hourly and per-GB charges, at the price of nodes with public addresses: the security
groups are what keeps them closed. The subnets carry the tags `kubernetes.io/role/elb = 1` and
`kubernetes.io/cluster/<name> = shared`, which is how the AWS Load Balancer Controller finds where to put
internet-facing load balancers. The diagram's `eip` and `nat_gateway` nodes show what actually exists.

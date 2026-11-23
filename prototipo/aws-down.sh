#!/usr/bin/env bash
# Remove TUDO o que o aws-up.sh criou (e só isso): instâncias, volumes, security group e key pair.
# Procura pelos IDs gravados em .state/ e também pela tag Project=chi-bench-proto, para não deixar sobras.
set -uo pipefail
cd "$(dirname "$0")"
export AWS_REGION=${AWS_REGION:-us-east-1}
ST=.state
[[ -f $ST/resources.env ]] && source $ST/resources.env

ids=$(aws ec2 describe-instances --filters Name=tag:Project,Values=chi-bench-proto \
  Name=instance-state-name,Values=pending,running,stopping,stopped,shutting-down \
  --query 'Reservations[].Instances[].InstanceId' --output text)
if [[ -n "$ids" ]]; then
  echo "encerrando: $ids"
  aws ec2 terminate-instances --instance-ids $ids >/dev/null
  aws ec2 wait instance-terminated --instance-ids $ids
fi

for v in $(aws ec2 describe-volumes --filters Name=tag:Project,Values=chi-bench-proto --query 'Volumes[].VolumeId' --output text); do
  echo "apagando volume $v"; aws ec2 delete-volume --volume-id $v
done

sgs=$(aws ec2 describe-security-groups --filters Name=tag:Project,Values=chi-bench-proto --query 'SecurityGroups[].GroupId' --output text)
for sg in ${SG:-} $sgs; do
  aws ec2 delete-security-group --group-id $sg 2>/dev/null && echo "apagado SG $sg"
done

keys=$(aws ec2 describe-key-pairs --filters Name=tag:Project,Values=chi-bench-proto --query 'KeyPairs[].KeyName' --output text)
for k in ${KEY:-} $keys; do
  aws ec2 delete-key-pair --key-name $k && echo "apagada key pair $k"
done

echo "--- sobras com a tag Project=chi-bench-proto (deve ficar vazio):"
aws ec2 describe-instances --filters Name=tag:Project,Values=chi-bench-proto Name=instance-state-name,Values=pending,running,stopping,stopped \
  --query 'Reservations[].Instances[].InstanceId' --output text
aws ec2 describe-volumes --filters Name=tag:Project,Values=chi-bench-proto --query 'Volumes[].VolumeId' --output text
aws ec2 describe-security-groups --filters Name=tag:Project,Values=chi-bench-proto --query 'SecurityGroups[].GroupId' --output text
aws ec2 describe-key-pairs --filters Name=tag:Project,Values=chi-bench-proto --query 'KeyPairs[].KeyName' --output text
rm -rf $ST

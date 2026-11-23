#!/usr/bin/env bash
# Protótipo: cria 3 × m5.xlarge (clickhouse, influxdb, hub) na conta do perfil AWS atual.
# Tudo recebe a tag Project=chi-bench-proto e é registrado em .state/ para o aws-down.sh.
# Trava de custo: cada instância se desliga (e é ENCERRADA) sozinha após MAX_MIN minutos.
set -euo pipefail
cd "$(dirname "$0")"
export AWS_REGION=${AWS_REGION:-us-east-1}
TYPE=${TYPE:-m5.xlarge}
MAX_MIN=${MAX_MIN:-240}
RUN=chi-bench-proto-$(date -u +%Y%m%d%H%M%S)
ST=.state; mkdir -p $ST
[[ -f $ST/resources.env ]] && { echo "já existe $ST/resources.env; rode aws-down.sh antes" >&2; exit 1; }
tag="ResourceType=%s,Tags=[{Key=Project,Value=chi-bench-proto},{Key=Run,Value=$RUN}%s]"

VPC=$(aws ec2 describe-vpcs --filters Name=is-default,Values=true --query 'Vpcs[0].VpcId' --output text)
SUBNET=$(aws ec2 describe-subnets --filters Name=vpc-id,Values=$VPC Name=availability-zone,Values=${AWS_REGION}a \
  --query 'Subnets[0].SubnetId' --output text)
AMI=$(aws ssm get-parameter --name /aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id \
  --query Parameter.Value --output text)
MYIP=$(curl -s https://checkip.amazonaws.com)

aws ec2 create-key-pair --key-name $RUN --query KeyMaterial --output text \
  --tag-specifications "$(printf "$tag" key-pair "")" > $ST/key.pem
chmod 600 $ST/key.pem
echo "RUN=$RUN" > $ST/resources.env
echo "KEY=$RUN" >> $ST/resources.env

SG=$(aws ec2 create-security-group --group-name $RUN --description "prototipo clickhouse x influxdb" --vpc-id $VPC \
  --tag-specifications "$(printf "$tag" security-group "")" --query GroupId --output text)
echo "SG=$SG" >> $ST/resources.env
aws ec2 authorize-security-group-ingress --group-id $SG --protocol tcp --port 22 --cidr $MYIP/32 >/dev/null
aws ec2 authorize-security-group-ingress --group-id $SG --protocol -1 --source-group $SG >/dev/null

cat > $ST/user-data.sh <<EOF
#!/bin/bash
shutdown -h +$MAX_MIN
apt-get update -q && apt-get install -y -q docker.io python3-venv
usermod -aG docker ubuntu
EOF

for role in clickhouse influxdb hub; do
  id=$(aws ec2 run-instances --image-id $AMI --instance-type $TYPE --key-name $RUN \
    --subnet-id $SUBNET --security-group-ids $SG --associate-public-ip-address \
    --instance-initiated-shutdown-behavior terminate \
    --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=30,VolumeType=gp3,DeleteOnTermination=true}' \
    --user-data file://$ST/user-data.sh \
    --tag-specifications "$(printf "$tag" instance ",{Key=Name,Value=lab-bench-$role}")" \
                         "$(printf "$tag" volume "")" \
    --query 'Instances[0].InstanceId' --output text)
  echo "${role^^}_ID=$id" >> $ST/resources.env
  echo "$role: $id"
done
source $ST/resources.env
aws ec2 wait instance-running --instance-ids $CLICKHOUSE_ID $INFLUXDB_ID $HUB_ID
for role in clickhouse influxdb hub; do
  v=${role^^}_ID
  read pub priv < <(aws ec2 describe-instances --instance-ids ${!v} \
    --query 'Reservations[0].Instances[0].[PublicIpAddress,PrivateIpAddress]' --output text)
  echo "${role^^}_PUB=$pub" >> $ST/resources.env
  echo "${role^^}_PRIV=$priv" >> $ST/resources.env
done
cat $ST/resources.env

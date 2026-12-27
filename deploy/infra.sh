#!/bin/bash
# Chạy trong CloudShell (tab ap-south-1): tạo IAM Role, security group và máy EC2.
# Cách dùng: bash infra.sh "<public key SSH của tab album>"
set -euo pipefail
PUBKEY="${1:?Thiếu public key}"
BUCKET=smart-album-nhom14-6969
NAME=smart-album
export AWS_DEFAULT_REGION=ap-south-1 AWS_PAGER=""

echo "1/4 IAM Role: chỉ dùng được bucket của nhóm và Rekognition"
aws iam get-role --role-name $NAME-ec2 >/dev/null 2>&1 || aws iam create-role --role-name $NAME-ec2 \
  --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ec2.amazonaws.com"},"Action":"sts:AssumeRole"}]}' >/dev/null
aws iam put-role-policy --role-name $NAME-ec2 --policy-name $NAME-access --policy-document '{
  "Version":"2012-10-17","Statement":[
  {"Effect":"Allow","Action":["s3:GetObject","s3:PutObject","s3:DeleteObject"],"Resource":"arn:aws:s3:::'$BUCKET'/users/*"},
  {"Effect":"Allow","Action":"s3:GetObject","Resource":"arn:aws:s3:::'$BUCKET'/deploy/*"},
  {"Effect":"Allow","Action":"rekognition:DetectLabels","Resource":"*"}]}'
if ! aws iam get-instance-profile --instance-profile-name $NAME-ec2 >/dev/null 2>&1; then
  aws iam create-instance-profile --instance-profile-name $NAME-ec2 >/dev/null
  aws iam add-role-to-instance-profile --instance-profile-name $NAME-ec2 --role-name $NAME-ec2
  sleep 15
fi

echo "2/4 Security group: mở cổng 80 cho web"
read -r VPC DEFAULT_SG DB_HOST <<<"$(aws rds describe-db-instances --db-instance-identifier smartalbum-db \
  --query 'DBInstances[0].[DBSubnetGroup.VpcId,VpcSecurityGroups[0].VpcSecurityGroupId,Endpoint.Address]' --output text)"
WEB_SG=$(aws ec2 describe-security-groups --filters Name=vpc-id,Values=$VPC Name=group-name,Values=$NAME-web \
  --query 'SecurityGroups[0].GroupId' --output text)
if [ "$WEB_SG" = None ]; then
  WEB_SG=$(aws ec2 create-security-group --group-name $NAME-web --description "Smart Album web port 80" \
    --vpc-id $VPC --query GroupId --output text)
  aws ec2 authorize-security-group-ingress --group-id $WEB_SG --protocol tcp --port 80 --cidr 0.0.0.0/0 >/dev/null
fi

echo "3/4 Khóa SSH"
aws ec2 describe-key-pairs --key-names $NAME >/dev/null 2>&1 || \
  aws ec2 import-key-pair --key-name $NAME --public-key-material "$(echo -n "$PUBKEY" | base64 -w0)" >/dev/null

echo "4/4 Máy EC2 t3.micro"
AMI=$(aws ssm get-parameter --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 --query Parameter.Value --output text)
cat > /tmp/user-data.sh <<U
#!/bin/bash
aws s3 cp s3://$BUCKET/deploy/smart-album.zip /tmp/app.zip --region ap-south-1
mkdir -p /opt && cd /opt && python3 -m zipfile -e /tmp/app.zip /opt
bash /opt/smart-album/deploy/setup.sh "$BUCKET" "$DB_HOST" > /var/log/smart-album-setup.log 2>&1
U
ID=$(aws ec2 run-instances --image-id $AMI --instance-type t3.micro --key-name $NAME \
  --security-group-ids $DEFAULT_SG $WEB_SG --iam-instance-profile Name=$NAME-ec2 \
  --credit-specification CpuCredits=standard --metadata-options HttpTokens=required \
  --associate-public-ip-address \
  --block-device-mappings 'DeviceName=/dev/xvda,Ebs={VolumeSize=8,VolumeType=gp3,Encrypted=true}' \
  --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$NAME}]" \
  --user-data file:///tmp/user-data.sh --query 'Instances[0].InstanceId' --output text)
aws ec2 wait instance-running --instance-ids $ID
aws ec2 describe-instances --instance-ids $ID \
  --query 'Reservations[0].Instances[0].{May:InstanceId,IPNoiBo:PrivateIpAddress,Web:PublicDnsName}' --output table

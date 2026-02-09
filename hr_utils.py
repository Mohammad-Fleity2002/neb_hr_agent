import boto3
import base64
import hashlib
import hmac

# Your test HR user
USERNAME = "hr_user_2"
TEMP_PASSWORD = "Temp123!"
PERM_PASSWORD = "MyPassword123!"

REGION = "us-east-1"  # Change if needed
POOL_NAME = "HRAgentUserPool"
CLIENT_NAME = "HRAgentAppClient"

def get_or_create_cognito_pool():
    cognito_client = boto3.client("cognito-idp", region_name=REGION)
    print(cognito_client)
    # 1️⃣ Try to find an existing user pool
    pools = cognito_client.list_user_pools(MaxResults=60)["UserPools"]
    pool = next((p for p in pools if p["Name"] == POOL_NAME), None)

    if pool:
        pool_id = pool["Id"]
        print(f"ℹ️ Using existing pool: {POOL_NAME} ({pool_id})")
    else:
        # Create new User Pool
        pool_response = cognito_client.create_user_pool(
            PoolName=POOL_NAME,
            Policies={"PasswordPolicy": {"MinimumLength": 8}},
        )
        pool_id = pool_response["UserPool"]["Id"]
        print(f"✅ Created new pool: {POOL_NAME} ({pool_id})")

    # 2️⃣ Create App Client
    clients = cognito_client.list_user_pool_clients(UserPoolId=pool_id, MaxResults=60)["UserPoolClients"]
    client = next((c for c in clients if c["ClientName"] == CLIENT_NAME), None)

    if client:
        client_id = client["ClientId"]
        client_secret_resp = cognito_client.describe_user_pool_client(
            UserPoolId=pool_id, ClientId=client_id
        )
        client_secret = client_secret_resp["UserPoolClient"]["ClientSecret"]
        print(f"ℹ️ Using existing app client: {CLIENT_NAME}")
    else:
        app_client_resp = cognito_client.create_user_pool_client(
            UserPoolId=pool_id,
            ClientName=CLIENT_NAME,
            GenerateSecret=True,
            ExplicitAuthFlows=[
                "ALLOW_USER_PASSWORD_AUTH",
                "ALLOW_REFRESH_TOKEN_AUTH",
                "ALLOW_USER_SRP_AUTH",
            ],
        )
        client_id = app_client_resp["UserPoolClient"]["ClientId"]
        client_secret = app_client_resp["UserPoolClient"]["ClientSecret"]
        print(f"✅ Created new app client: {CLIENT_NAME}")

    # 3️⃣ Create user if not exists
    users = cognito_client.list_users(UserPoolId=pool_id, Limit=60)["Users"]
    if not any(u["Username"] == USERNAME for u in users):
        cognito_client.admin_create_user(
            UserPoolId=pool_id,
            Username=USERNAME,
            TemporaryPassword=TEMP_PASSWORD,
            MessageAction="SUPPRESS",
        )
        cognito_client.admin_set_user_password(
            UserPoolId=pool_id,
            Username=USERNAME,
            Password=PERM_PASSWORD,
            Permanent=True,
        )
        print(f"✅ Created HR user: {USERNAME}")

    # 4️⃣ Authenticate user and get bearer token
    message = bytes(USERNAME + client_id, "utf-8")
    key = bytes(client_secret, "utf-8")
    secret_hash = base64.b64encode(
        hmac.new(key, message, digestmod=hashlib.sha256).digest()
    ).decode()

    auth_resp = cognito_client.initiate_auth(
        ClientId=client_id,
        AuthFlow="USER_PASSWORD_AUTH",
        AuthParameters={
            "USERNAME": USERNAME,
            "PASSWORD": PERM_PASSWORD,
            "SECRET_HASH": secret_hash,
        },
    )
    # bearer_token = auth_resp["AuthenticationResult"]["AccessToken"]
    bearer_token = auth_resp["AuthenticationResult"]["IdToken"]

    discovery_url = f"https://cognito-idp.{REGION}.amazonaws.com/{pool_id}/.well-known/openid-configuration"

    return {
        "pool_id": pool_id,
        "client_id": client_id,
        "client_secret": client_secret,
        "bearer_token": bearer_token,
        "discovery_url": discovery_url,
    }

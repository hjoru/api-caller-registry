from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from constructs import Construct

JWT_AUDIENCE = "api-caller-registry"


class ApiCallerRegistryStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, *, allowed_callers: str, lambda_asset: str, **kwargs):
        super().__init__(scope, construct_id, **kwargs)

        # 明確建立 LogGroup（不用 log_retention，避免額外產生 custom resource Lambda 與 IAM role）
        log_group = logs.LogGroup(
            self,
            "ApiLogGroup",
            log_group_name=f"/api-caller-registry/{construct_id}/api",
            retention=logs.RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.DESTROY,
        )

        fn = lambda_.Function(
            self,
            "ApiFunction",
            runtime=lambda_.Runtime.PYTHON_3_12,
            architecture=lambda_.Architecture.X86_64,
            handler="caller_registry.handler.main",
            code=lambda_.Code.from_asset(lambda_asset),
            memory_size=256,
            timeout=Duration.seconds(10),
            log_group=log_group,
            environment={
                # 來源是 callers/callers.json；caller 新增/移除後重新部署即生效
                "ALLOWED_CALLERS": allowed_callers,
                "CALLERS_FILE": "/var/task/callers.json",
                "JWT_AUDIENCE": JWT_AUDIENCE,
                "JWT_MAX_LIFETIME_SECONDS": "3600",
            },
        )

        api = apigw.HttpApi(self, "HttpApi")
        api.add_routes(
            path="/hello",
            methods=[apigw.HttpMethod.GET],
            integration=integrations.HttpLambdaIntegration("ApiIntegration", fn),
        )

        CfnOutput(self, "ApiUrl", value=api.url or "")

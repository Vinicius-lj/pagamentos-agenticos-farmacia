import { App } from "aws-cdk-lib";
import { ContinuoStack } from "../lib/continuo-stack.js";

const app = new App();

new ContinuoStack(app, "Continuo", {
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: "us-east-1" },
});

import { Alert, Button, Card, Input } from "antd";
import { useState } from "react";
import { AppProviders } from "../theme";

const messages: Record<string, string> = {
  password: "Incorrect master password.",
  retry: "Too many attempts. Try again in one minute.",
  setup: "Set DASHBOARD_MASTER_PASSWORD in the backend environment, then restart ESPET.",
};

export function Login() {
  const [submitting, setSubmitting] = useState(false);
  const message = messages[new URLSearchParams(location.search).get("error") ?? ""];

  return (
    <AppProviders>
      <main className="espet-login">
        <Card className="espet-login-card">
          <form method="post" action="/login" onSubmit={() => setSubmitting(true)}>
            <img src="/static/brand/espet_logo.png" alt="" width="48" height="48" />
            <h1>Sign in to ESPET</h1>
            {message && <Alert type="error" message={message} showIcon />}
            <label htmlFor="master-password">Master password</label>
            <Input.Password
              id="master-password"
              name="password"
              autoComplete="current-password"
              required
              size="large"
            />
            <Button type="primary" htmlType="submit" size="large" loading={submitting} block>
              Sign in
            </Button>
          </form>
        </Card>
      </main>
    </AppProviders>
  );
}

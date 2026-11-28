import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { useState } from 'react';
import { Alert, Button } from '@mui/material';
import SchoolOutlined from '@mui/icons-material/SchoolOutlined';
import ArrowForward from '@mui/icons-material/ArrowForward';
import { api, explain } from '../services/api';
import { oidc } from '../services/oidc';
import type { AuthConfig } from '../services/types';
import { Field } from '../components/ui';

const credentials = z.object({
  username: z.string().trim().min(1, 'Enter your username').max(120),
  password: z.string().min(1, 'Enter your password').max(128),
});

export function Brand() {
  return <div className="brand">
    <span className="brand-mark"><SchoolOutlined /></span>
    <span>ICMS <small>ENTERPRISE</small></span>
  </div>;
}

export function Login({ config, signedIn }: { config: AuthConfig; signedIn: () => Promise<void> }) {
  const [error, setError] = useState('');
  const [redirecting, setRedirecting] = useState(false);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<z.infer<typeof credentials>>({
    resolver: zodResolver(credentials),
  });
  const { ref: usernameRef, ...usernameField } = register('username');
  const { ref: passwordRef, ...passwordField } = register('password');
  async function signIn(values: z.infer<typeof credentials>) {
    setError('');
    try {
      await api('/auth/session', { method: 'POST', body: values });
      await signedIn();
    } catch (reason) {
      setError(explain(reason));
    }
  }
  async function federated() {
    setError('');
    setRedirecting(true);
    try { await oidc(config).signinRedirect(); }
    catch (reason) { setError(explain(reason)); setRedirecting(false); }
  }
  return <main className="login-page">
    <section className="login-content">
      <Brand />
      <div className="sign-in">
        <h1>Sign in to ICMS</h1>
        <p>Access your institution’s administration workspace.</p>
        {error && <Alert severity="error">{error}</Alert>}
        {config.mode === 'local' ? <form className="sign-in-fields" onSubmit={(event) => void handleSubmit(signIn)(event)}>
          <Field label="Username" autoComplete="username" {...usernameField} inputRef={usernameRef}
            error={!!errors.username} helperText={errors.username?.message} />
          <Field type="password" label="Password" autoComplete="current-password" {...passwordField} inputRef={passwordRef}
            error={!!errors.password} helperText={errors.password?.message} />
          <Button type="submit" variant="contained" size="large" endIcon={<ArrowForward />} loading={isSubmitting}>Sign in</Button>
        </form> :
          <Button onClick={() => void federated()} loading={redirecting} variant="contained" size="large"
            endIcon={<ArrowForward />}>Sign in with your institution</Button>}
      </div>
      <footer>IKRGY Infotech Pvt Ltd</footer>
    </section>
    <div className="login-image" aria-hidden="true" />
  </main>;
}

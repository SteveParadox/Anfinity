import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { useAuth } from '@/contexts/AuthContext';
import { api, ApiError } from '@/lib/api';

export default function PasswordRecoveryPage({ reset = false }: { reset?: boolean }) {
  const location = useLocation();
  const { logout, user } = useAuth();
  const [token] = useState(() => reset ? new URLSearchParams(location.hash.slice(1)).get('token') : null);
  const [email, setEmail] = useState((location.state as { email?: string } | null)?.email ?? '');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const invalidLink = reset && (!token || !/^[A-Za-z0-9_-]{43}$/.test(token));

  useEffect(() => {
    if (reset && window.location.hash) {
      window.history.replaceState(window.history.state, '', window.location.pathname + window.location.search);
    }
  }, [reset]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting || invalidLink || message) return;
    setError('');
    if (reset && password !== confirmation) {
      setError('The passwords do not match.');
      return;
    }
    setSubmitting(true);
    try {
      if (reset && token) {
        const response = await api.resetPassword(token, password);
        if (user) await logout();
        setPassword('');
        setConfirmation('');
        setMessage(response.message);
      } else {
        const response = await api.requestPasswordReset(email.trim());
        setMessage(response.message);
      }
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 429) {
        setError('Too many attempts. Wait a minute and try again.');
      } else if (cause instanceof ApiError && cause.status === 400) {
        setError(cause.message);
      } else if (cause instanceof ApiError && cause.status === 422) {
        setError(reset ? 'Check your reset link and password.' : 'Enter a valid email address.');
      } else {
        setError('Password recovery is temporarily unavailable. Try again later.');
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-background p-4 text-foreground">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>{reset ? 'Reset your password' : 'Forgot your password?'}</CardTitle>
          <CardDescription>
            {reset ? 'Choose a new password for your Anfinity account.' : 'Enter the email you use to sign in to Anfinity.'}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {(error || invalidLink) && (
            <Alert variant="destructive">
              <AlertDescription>{error || 'This reset link is invalid. Request a new link.'}</AlertDescription>
            </Alert>
          )}
          {message && <p role="status">{message}</p>}
          {!invalidLink && !message && (
            <form onSubmit={submit} className="space-y-4">
              {reset ? (
                <>
                  <label className="block space-y-1">
                    <span>New password</span>
                    <Input type="password" autoComplete="new-password" minLength={10} maxLength={128}
                      aria-describedby="password-policy" required value={password}
                      onChange={(event) => setPassword(event.target.value)} />
                    <small id="password-policy" className="text-muted-foreground">
                      Use 10–128 characters, including an uppercase letter, a lowercase letter, and a number.
                    </small>
                  </label>
                  <label className="block space-y-1">
                    <span>Confirm password</span>
                    <Input type="password" autoComplete="new-password" minLength={10} maxLength={128}
                      required value={confirmation} onChange={(event) => setConfirmation(event.target.value)} />
                  </label>
                </>
              ) : (
                <label className="block space-y-1">
                  <span>Email</span>
                  <Input type="email" autoComplete="email" maxLength={255} required
                    value={email} onChange={(event) => setEmail(event.target.value)} />
                </label>
              )}
              <Button type="submit" disabled={submitting} className="w-full">
                {submitting ? 'Submitting…' : reset ? 'Reset password' : 'Send reset link'}
              </Button>
            </form>
          )}
          <div className="flex flex-wrap justify-between gap-2 text-sm">
            <Link to="/login" className="underline">Back to sign in</Link>
            {reset && !message && <Link to="/forgot-password" className="underline">Request a new link</Link>}
          </div>
        </CardContent>
      </Card>
    </main>
  );
}

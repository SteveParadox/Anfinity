/**
 * Login Page Component
 * Refined, architectural login interface with elegant motion and spatial depth
 */

import { useState } from 'react';
import { useLocation, useNavigate, Link } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Loader2, LogIn, AlertCircle, Chrome } from 'lucide-react';
import { PRODUCT_NAME, PRODUCT_ONE_LINER } from '@/lib/productModel';
import { cn } from '@/lib/utils';

function sanitizeRedirectPath(value: string | null): string {
  if (!value || !value.startsWith('/') || value.startsWith('//') || value.includes('\\')) {
    return '/dashboard';
  }
  return value;
}

export function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { login, loginWithGoogle, isLoading, error, clearError } = useAuth();
  const redirectTo = (location.state as { from?: { pathname?: string; search?: string } } | null)?.from;
  const oauthParams = new URLSearchParams(location.search);
  const oauthError = oauthParams.get('oauth_error');
  const displayError = error || oauthError;
  const redirectPath = redirectTo
    ? `${redirectTo.pathname || ''}${redirectTo.search || ''}`
    : sanitizeRedirectPath(oauthParams.get('redirect'));

  const [formData, setFormData] = useState({
    email: '',
    password: '',
  });
  const [validationErrors, setValidationErrors] = useState<Record<string, string>>({});
  const [focusedField, setFocusedField] = useState<string | null>(null);

  const validateForm = (): boolean => {
    const errors: Record<string, string> = {};
    if (!formData.email) {
      errors.email = 'Email is required';
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(formData.email)) {
      errors.email = 'Invalid email format';
    }
    if (!formData.password) {
      errors.password = 'Password is required';
    } else if (formData.password.length < 8) {
      errors.password = 'Password must be at least 8 characters';
    }
    setValidationErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    clearError();
    if (!validateForm()) return;
    try {
      await login(formData.email, formData.password);
      navigate(redirectPath);
    } catch {}
  };

  const handleGoogleLogin = async () => {
    clearError();
    try {
      await loginWithGoogle(redirectPath);
    } catch {}
  };

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
    if (validationErrors[name]) {
      setValidationErrors((prev) => ({ ...prev, [name]: '' }));
    }
  };

  return (
    <>

      <div className="login-root">
        {/* Ambient background elements */}
        <div className="orb orb-1" />
        <div className="orb orb-2" />
        <div className="orb orb-3" />
        <div className="grid-overlay" />

        <div className="login-wrapper">
          {/* Left brand strip */}
          <div className="brand-panel">
            <div>
              <div className="brand-logo-mark">
                <LogIn size={20} color="#fff" strokeWidth={2} />
              </div>
              <div className="brand-name">{PRODUCT_NAME}</div>
              <div className="brand-tagline">AI Knowledge<br />Operating System</div>
            </div>

            <div className="brand-features">
              {[
                'Semantic search across all your knowledge',
                'Multi-source document ingestion',
                'Real-time AI Q&A on your data',
              ].map((feat, i) => (
                <div className="brand-feature" key={i}>
                  <div className="brand-feature-dot" />
                  <div className="brand-feature-text">{feat}</div>
                </div>
              ))}
            </div>

            <div className="brand-footer-text">
              Searchable, cited, permission-aware
            </div>
          </div>

          {/* Right form panel */}
          <div className="form-panel">
            <div className="form-heading">Welcome back</div>
            <div className="form-subheading">{PRODUCT_ONE_LINER}</div>

            {/* Auth error */}
            {displayError && (
              <div className="error-alert">
                <AlertCircle size={15} />
                <span>{displayError}</span>
              </div>
            )}

            <form onSubmit={handleSubmit}>
              {/* Email */}
              <div className="field-group">
                <label className="field-label">Email address</label>
                <div className="field-wrap">
                  <input
                    className={`field-input${validationErrors.email ? ' error' : ''}`}
                    type="email"
                    name="email"
                    placeholder="you@example.com"
                    value={formData.email}
                    onChange={handleInputChange}
                    disabled={isLoading}
                    onFocus={() => setFocusedField('email')}
                    onBlur={() => setFocusedField(null)}
                  />
                </div>
                {validationErrors.email && (
                  <div className="field-error">
                    <AlertCircle size={11} />
                    {validationErrors.email}
                  </div>
                )}
              </div>

              {/* Password */}
              <div className="field-group">
                <label className="field-label">Password</label>
                <div className="field-wrap">
                  <input
                    className={`field-input${validationErrors.password ? ' error' : ''}`}
                    type="password"
                    name="password"
                    placeholder="••••••••"
                    value={formData.password}
                    onChange={handleInputChange}
                    disabled={isLoading}
                    onFocus={() => setFocusedField('password')}
                    onBlur={() => setFocusedField(null)}
                  />
                </div>
                {validationErrors.password && (
                  <div className="field-error">
                    <AlertCircle size={11} />
                    {validationErrors.password}
                  </div>
                )}
              </div>

              <div style={{ textAlign: 'right' }}>
                <Link to="/forgot-password" state={{ email: formData.email }} className="signup-link">
                  Forgot password?
                </Link>
              </div>

              {/* Submit */}
              <button type="submit" className="submit-btn" disabled={isLoading}>
                {isLoading ? (
                  <>
                    <Loader2 size={16} className="animate-spin" />
                    Signing in…
                  </>
                ) : (
                  <>
                    <LogIn size={15} />
                    Sign In
                  </>
                )}
              </button>
            </form>

            {/* Divider + signup */}
            <div className="divider">
              <div className="divider-line" />
              <span className="divider-text">or</span>
              <div className="divider-line" />
            </div>

            <button type="button" className="google-auth-btn" disabled={isLoading} onClick={handleGoogleLogin}>
              {isLoading ? (
                <Loader2 size={15} className="animate-spin" />
              ) : (
                <Chrome size={15} />
              )}
              Continue with Google
            </button>

            <div className="signup-row">
              Don't have an account?{' '}
              <Link to="/register" className="signup-link">
                Create one free
              </Link>
            </div>
          </div>
        </div>

        <div className="page-footer">
          By signing in you agree to our Terms of Service and Privacy Policy
        </div>
      </div>
    </>
  );
}

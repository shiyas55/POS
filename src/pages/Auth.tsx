import { useState, useEffect } from 'react';
import { ArrowRight, ShieldCheck, Monitor, Fingerprint, RefreshCw } from 'lucide-react';
import { api } from '../services/api';
import { useStore } from '../context/StoreContext';
import { Field, Form } from '../components/ui';

export default function Auth() {
  const { status, error, login, loadStatus, act } = useStore();
  const [working, setWorking] = useState(false);
  const [message, setMessage] = useState('');
  const [booting, setBooting] = useState(true);

  useEffect(() => {
    const t = setTimeout(() => setBooting(false), 650);
    return () => clearTimeout(t);
  }, []);

  const setup = status?.needs_setup;

  return (
    <div className={`auth-screen ${booting ? 'auth-booting' : 'auth-ready'}`}>
      <div className="auth-brand">
        <div className="brand-mark large auth-logo-anim">
          p<span />
        </div>
        <h1>
          Offline POS<span>PRO</span>
        </h1>
        <p>
          Your store. Your data.
          <br />
          Everything in one place.
        </p>
        <div className="auth-points">
          <span>
            <Monitor size={18} />
            Desktop &amp; touch workspace
          </span>
          <span>
            <ShieldCheck size={18} />
            Works entirely offline
          </span>
          <span>
            <Fingerprint size={18} />
            Secure local accounts
          </span>
        </div>
        <small>RETAIL WORKSPACE · VERSION 1.0</small>
      </div>

      <div className="auth-panel">
        <div className="auth-form auth-card-anim">
          <span className="eyebrow">WELCOME TO YOUR WORKSPACE</span>
          <h2>{setup ? 'Set up your store' : 'Sign in to your register'}</h2>
          <p>
            {setup
              ? 'Create your administrator account to get started.'
              : 'Enter your local account details to continue.'}
          </p>
          {error ? (
            <div className="alert error">
              {error}
              <button className="button" onClick={loadStatus}>
                <RefreshCw size={16} />
                Retry connection
              </button>
            </div>
          ) : !status ? (
            <div className="auth-loading-row">
              <span className="auth-pulse-dot" />
              <span>Starting local database engine…</span>
            </div>
          ) : (
            <Form
              onSubmit={async (f) => {
                setWorking(true);
                setMessage('');
                try {
                  const username = String(f.get('username'));
                  const password = String(f.get('password'));
                  if (setup) {
                    await api('setup', {
                      username,
                      password,
                      name: f.get('name'),
                      business_name: f.get('business_name'),
                    });
                    await loadStatus();
                  }
                  await login(username, password);
                  if (setup && f.get('demo')) await act('demo', {}, 'Demo catalogue loaded');
                } catch (e) {
                  setMessage(e instanceof Error ? e.message : String(e));
                } finally {
                  setWorking(false);
                }
              }}
            >
              {setup && (
                <>
                  <Field label="Business name">
                    <input name="business_name" required placeholder="Your business name" />
                  </Field>
                  <Field label="Your name">
                    <input name="name" required placeholder="Administrator name" />
                  </Field>
                </>
              )}
              <Field label="Username">
                <input
                  name="username"
                  autoComplete="username"
                  required
                  placeholder="Enter username"
                  autoFocus
                />
              </Field>
              <Field
                label="Password"
                hint={setup ? 'At least 8 characters. Stored securely on this computer.' : undefined}
              >
                <input
                  type="password"
                  name="password"
                  autoComplete={setup ? 'new-password' : 'current-password'}
                  minLength={setup ? 8 : undefined}
                  required
                  placeholder="Enter password"
                />
              </Field>
              {setup && (
                <label className="check">
                  <input type="checkbox" name="demo" />
                  Load a demo product catalogue for evaluation
                </label>
              )}
              {message && <div className="alert error">{message}</div>}
              <button disabled={working} className="button primary auth-submit">
                {working ? 'Please wait…' : setup ? 'Create workspace' : 'Sign in'}
                <ArrowRight size={18} />
              </button>
            </Form>
          )}
          <div className="auth-foot">
            <span className="status-dot" />
            Local database · No internet required
          </div>
        </div>
      </div>
    </div>
  );
}

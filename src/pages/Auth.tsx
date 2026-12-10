import { useState, useEffect, useRef } from 'react';
import {
  User,
  Lock,
  RefreshCw,
  ShieldCheck,
  Store,
  KeyRound,
  Copy,
  Upload,
  ArrowLeft,
  ArrowRight,
  Hash,
} from 'lucide-react';
import { api } from '../services/api';
import { useStore } from '../context/StoreContext';

export default function Auth() {
  const { status, error, login, loadStatus, act, notify } = useStore();
  const [working, setWorking] = useState(false);
  const [message, setMessage] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [forgotView, setForgotView] = useState(false);
  const [booting, setBooting] = useState(true);

  // Fresh installation multi-step wizard state
  const [step, setStep] = useState<1 | 2>(1);
  const [shopId, setShopId] = useState('SHOP-001');
  const [businessName, setBusinessName] = useState('');
  const [adminName, setAdminName] = useState('');
  const [setupUser, setSetupUser] = useState('admin');
  const [setupPass, setSetupPass] = useState('');
  const [loadDemo, setLoadDemo] = useState(false);
  const [activationKey, setActivationKey] = useState('');
  const terplicRef = useRef<HTMLInputElement>(null);

  // Sign-in state
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');

  useEffect(() => {
    const t = setTimeout(() => setBooting(false), 550);
    return () => clearTimeout(t);
  }, []);

  const setup = status?.needs_setup;
  const shopName = status?.business_name || 'Offline POS Pro';
  const shopLogo = status?.business_logo || '';
  const activeShopId = status?.shop_id || '';
  const systemId = status?.license?.system_id || '';

  async function handleLoginSubmit(e: React.FormEvent) {
    e.preventDefault();
    setWorking(true);
    setMessage('');
    try {
      await login(username, password);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setWorking(false);
    }
  }

  function handleStep1Next(e: React.FormEvent) {
    e.preventDefault();
    setMessage('');
    if (!businessName.trim() || !adminName.trim() || !setupUser.trim()) {
      setMessage('Please fill in shop name, administrator name, and username.');
      return;
    }
    if (setupPass.length < 8) {
      setMessage('Administrator password must be at least 8 characters.');
      return;
    }
    setStep(2);
  }

  async function handleFinishInstall(e: React.FormEvent) {
    e.preventDefault();
    setWorking(true);
    setMessage('');
    try {
      await api('setup', {
        shop_id: shopId.trim() || 'SHOP-001',
        business_name: businessName.trim(),
        name: adminName.trim(),
        username: setupUser.trim(),
        password: setupPass,
      });
      await loadStatus();
      await login(setupUser.trim(), setupPass);
      if (activationKey.trim()) {
        try {
          await act(
            'activate',
            { key: activationKey.trim(), customer: businessName.trim() },
            'Workspace created and licence activated'
          );
        } catch (licErr) {
          // Setup and login succeeded; show activation warning without blocking entry
          notify(
            `Account created, but activation key failed: ${
              licErr instanceof Error ? licErr.message : String(licErr)
            }`,
            true
          );
        }
      }
      if (loadDemo) {
        await act('demo', {}, 'Demo catalogue loaded');
      }
    } catch (err) {
      setMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setWorking(false);
    }
  }

  return (
    <div className={`auth-popup-screen ${booting ? 'auth-booting' : 'auth-ready'}`}>
      {/* Dimmed background POS software shell preview + watermark logo */}
      <div className="auth-bg-software" aria-hidden="true">
        <div className="auth-bg-sidebar">
          <div className="brand-mark">
            p<span />
          </div>
          {Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="auth-bg-nav-dot" />
          ))}
        </div>
        <div className="auth-bg-workspace">
          <div className="auth-bg-topbar">
            <span />
            <span />
          </div>
          <div className="auth-bg-panes">
            <div className="auth-bg-cart">
              <div className="auth-bg-row" />
              <div className="auth-bg-row" />
              <div className="auth-bg-row short" />
            </div>
            <div className="auth-bg-tiles">
              {Array.from({ length: 8 }).map((_, i) => (
                <div key={i} className="auth-bg-tile" />
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Large subtle background software logo watermark */}
      <div className="auth-bg-watermark" aria-hidden="true">
        {shopLogo ? (
          <img src={shopLogo} alt="" className="auth-bg-watermark-img" />
        ) : (
          <div className="brand-mark watermark">
            p<span />
          </div>
        )}
        <span>
          offline<span>pos</span>
        </span>
      </div>

      {/* Centered Frappe-style Pop-up Card */}
      <div className="auth-popup-center auth-card-anim">
        <div className="auth-popup-brand">
          <div className="auth-popup-logo auth-logo-anim">
            {shopLogo ? (
              <img src={shopLogo} alt={shopName} />
            ) : (
              <div className="brand-mark large">
                p<span />
              </div>
            )}
          </div>
          <h1>{setup ? 'Install Offline POS Pro' : `Login to ${shopName}`}</h1>
          {activeShopId && !setup && <span className="auth-shop-chip">{activeShopId}</span>}
        </div>

        <div className="auth-popup-card">
          {error ? (
            <div className="alert error">
              <div>{error}</div>
              <button
                type="button"
                className="button"
                style={{ marginTop: 10 }}
                onClick={loadStatus}
              >
                <RefreshCw size={16} />
                Retry connection
              </button>
            </div>
          ) : !status ? (
            <div className="auth-loading-row">
              <span className="auth-pulse-dot" />
              <span>Starting local database engine…</span>
            </div>
          ) : setup ? (
            <>
              <div className="auth-wizard-steps">
                <span className={step === 1 ? 'active' : 'done'}>1. Shop &amp; Admin</span>
                <span className={step === 2 ? 'active' : ''}>2. Activate</span>
              </div>

              {step === 1 ? (
                <form onSubmit={handleStep1Next}>
                  <div className="auth-input-wrap">
                    <Hash size={16} />
                    <input
                      aria-label="Shop ID"
                      value={shopId}
                      onChange={(e) => setShopId(e.target.value)}
                      placeholder="Shop ID (e.g. SHOP-001)"
                      required
                    />
                  </div>
                  <div className="auth-input-wrap">
                    <Store size={16} />
                    <input
                      aria-label="Business name"
                      value={businessName}
                      onChange={(e) => setBusinessName(e.target.value)}
                      placeholder="Shop / Business name"
                      required
                      autoFocus
                    />
                  </div>
                  <div className="auth-input-wrap">
                    <User size={16} />
                    <input
                      aria-label="Your name"
                      value={adminName}
                      onChange={(e) => setAdminName(e.target.value)}
                      placeholder="Administrator full name"
                      required
                    />
                  </div>
                  <div className="auth-input-wrap">
                    <User size={16} />
                    <input
                      aria-label="Username"
                      value={setupUser}
                      onChange={(e) => setSetupUser(e.target.value)}
                      placeholder="Admin username (e.g. admin)"
                      autoComplete="username"
                      required
                    />
                  </div>
                  <div className="auth-input-wrap">
                    <Lock size={16} />
                    <input
                      type={showPassword ? 'text' : 'password'}
                      aria-label="Password"
                      value={setupPass}
                      onChange={(e) => setSetupPass(e.target.value)}
                      placeholder="Admin password (min 8 chars)"
                      autoComplete="new-password"
                      minLength={8}
                      required
                    />
                    <button
                      type="button"
                      className="auth-show-btn"
                      onClick={() => setShowPassword(!showPassword)}
                    >
                      {showPassword ? 'Hide' : 'Show'}
                    </button>
                  </div>
                  <label className="check" style={{ margin: '10px 0 12px' }}>
                    <input
                      type="checkbox"
                      checked={loadDemo}
                      onChange={(e) => setLoadDemo(e.target.checked)}
                    />
                    Load demo product catalogue for evaluation
                  </label>
                  {message && <div className="alert error">{message}</div>}
                  <button type="submit" className="auth-popup-submit auth-submit-flex">
                    <span>Next: Licence Activation</span>
                    <ArrowRight size={16} />
                  </button>
                </form>
              ) : (
                <form onSubmit={handleFinishInstall}>
                  <div className="auth-step2-info">
                    Copy your System ID to generate an offline Ed25519 key in Textile ERP, or
                    start immediately with a 30-day evaluation trial.
                  </div>
                  <div className="auth-sysid-box">
                    <span className="mono">{systemId}</span>
                    <button
                      type="button"
                      className="auth-show-btn"
                      onClick={() =>
                        navigator.clipboard
                          .writeText(systemId)
                          .then(() => notify('System ID copied'))
                          .catch(() => {})
                      }
                      title="Copy System ID"
                    >
                      <Copy size={14} />
                    </button>
                  </div>
                  <div className="auth-input-wrap" style={{ alignItems: 'flex-start', paddingTop: 10 }}>
                    <KeyRound size={16} style={{ marginTop: 3 }} />
                    <textarea
                      aria-label="Activation key"
                      className="mono"
                      rows={3}
                      value={activationKey}
                      onChange={(e) => setActivationKey(e.target.value)}
                      placeholder="Optional: Paste TK1-… activation key"
                    />
                  </div>
                  <div className="auth-step2-actions">
                    <button
                      type="button"
                      className="auth-back-btn"
                      onClick={() => {
                        setMessage('');
                        setStep(1);
                      }}
                    >
                      <ArrowLeft size={15} />
                      Back
                    </button>
                    <button
                      type="button"
                      className="auth-back-btn"
                      onClick={() => terplicRef.current?.click()}
                    >
                      <Upload size={15} />
                      Import .terplic
                    </button>
                    <input
                      hidden
                      ref={terplicRef}
                      type="file"
                      accept=".terplic,.json,.txt"
                      onChange={async (e) => {
                        const file = e.target.files?.[0];
                        if (file) setActivationKey(await file.text());
                        e.target.value = '';
                      }}
                    />
                  </div>
                  {message && <div className="alert error">{message}</div>}
                  <button disabled={working} type="submit" className="auth-popup-submit">
                    {working
                      ? 'Installing workspace…'
                      : activationKey.trim()
                      ? 'Activate & Create Workspace'
                      : 'Start 30-Day Trial & Install'}
                  </button>
                </form>
              )}
            </>
          ) : forgotView ? (
            <div>
              <h3 style={{ marginBottom: 8, color: '#171d23' }}>Password Recovery</h3>
              <p className="auth-step2-info">
                Offline POS Pro stores passwords locally using Argon2id encryption and cannot
                recover passwords over the internet. Ask your store <b>Administrator</b> or{' '}
                <b>Technician</b> to sign in and set a new password under{' '}
                <b>Users &amp; roles</b>.
              </p>
              <button
                type="button"
                className="auth-popup-submit auth-submit-flex"
                onClick={() => {
                  setForgotView(false);
                  setMessage('');
                }}
              >
                <ArrowLeft size={16} />
                <span>Back to Sign in</span>
              </button>
            </div>
          ) : (
            <form onSubmit={handleLoginSubmit}>
              <div className="auth-input-wrap">
                <User size={16} />
                <input
                  name="username"
                  aria-label="Username"
                  autoComplete="username"
                  value={username}
                  onChange={(e) => {
                    setUsername(e.target.value);
                    if (message) setMessage('');
                  }}
                  required
                  placeholder="Username"
                  autoFocus
                />
              </div>

              <div className="auth-input-wrap">
                <Lock size={16} />
                <input
                  type={showPassword ? 'text' : 'password'}
                  name="password"
                  aria-label="Password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (message) setMessage('');
                  }}
                  required
                  placeholder="Password"
                />
                <button
                  type="button"
                  className="auth-show-btn"
                  onClick={() => setShowPassword(!showPassword)}
                >
                  {showPassword ? 'Hide' : 'Show'}
                </button>
              </div>

              <div className="auth-forgot-row">
                <button
                  type="button"
                  className="auth-forgot-link"
                  onClick={() => setForgotView(true)}
                >
                  Forgot Password?
                </button>
              </div>

              {message && (
                <div className="alert error" role="alert">
                  <span>{message}</span>
                  <button
                    type="button"
                    className="auth-retry-link"
                    onClick={() => {
                      setPassword('');
                      setMessage('');
                    }}
                  >
                    Clear &amp; try again
                  </button>
                </div>
              )}

              <button disabled={working} className="auth-popup-submit">
                {working ? 'Please wait…' : 'Sign in'}
              </button>
            </form>
          )}
        </div>

        <div className="auth-popup-foot">
          <ShieldCheck size={14} />
          <span>Offline POS Pro · Local Database · Version 1.0</span>
        </div>
      </div>
    </div>
  );
}

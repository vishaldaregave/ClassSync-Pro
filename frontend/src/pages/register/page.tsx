import { useState, useEffect } from 'react';
import { useNavigate, Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/hooks/useAuth';
import { useT } from '@/lib/i18n';

export default function RegisterPage() {
  const navigate = useNavigate();
  const t = useT();
  const { register, sendRegisterCode } = useAuth();
  // Return to a ?redirect= path after registering (e.g. from the meeting page); internal paths only.
  const [sp] = useSearchParams();
  const rawRedirect = sp.get('redirect') || '/';
  const redirect = rawRedirect.startsWith('/') && !rawRedirect.startsWith('//') ? rawRedirect : '/';
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [code, setCode] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [err, setErr] = useState('');
  const [info, setInfo] = useState('');
  const [busy, setBusy] = useState(false);
  const [sending, setSending] = useState(false);
  const [cooldown, setCooldown] = useState(0);   // Countdown after sending the verification code (seconds)

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setTimeout(() => setCooldown((n) => n - 1), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  const emailOk = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);

  const handleSendCode = async () => {
    if (sending || cooldown > 0) return;
    if (!emailOk) { setErr(t('enter_a_valid_email_first')); return; }
    setErr(''); setInfo('');
    setSending(true);
    try {
      await sendRegisterCode(email);
      setInfo(t('code_sent_check_your_inbox_it_may_be_in_spam'));
      setCooldown(60);
    } catch (e) {
      setErr(e instanceof Error ? e.message : t('failed_to_send'));
    } finally {
      setSending(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    if (!name || !email || !password || !code) {
      setErr(t('please_fill_in_your_name_email_password_and_v'));
      return;
    }
    if (password !== confirmPassword) {
      setErr(t('the_passwords_don_t_match'));
      return;
    }
    if (password.length < 6) {
      setErr(t('password_must_be_at_least_6_characters'));
      return;
    }
    setErr('');
    setBusy(true);
    try {
      await register(name, email, password, code);
      navigate(redirect);
    } catch (e) {
      setErr(e instanceof Error ? e.message : t('registration_failed'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex bg-background-50">
      <div className="hidden lg:flex lg:w-1/2 relative overflow-hidden">
        <div className="absolute inset-0 bg-gradient-to-br from-primary-500/90 via-primary-600/80 to-primary-800/90"></div>
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_70%_60%,rgba(255,255,255,0.1)_0%,transparent_60%)]"></div>
        <div className="relative z-10 flex flex-col justify-center px-16 text-background-50">
          <div className="w-14 h-14 flex items-center justify-center bg-background-50/20 rounded-2xl mb-8">
            <i className="ri-user-add-line text-3xl"></i>
          </div>
          <h1 className="text-4xl font-bold leading-tight mb-4">{t('join_class_notes')}</h1>
          <p className="text-lg opacity-90 leading-relaxed max-w-md">
            {t('create_your_account_and_start_capturing_every')}
          </p>
        </div>
      </div>

      <div className="flex-1 flex items-center justify-center px-8">
        <div className="w-full max-w-sm">
          <div className="lg:hidden mb-10 text-center">
            <div className="w-12 h-12 flex items-center justify-center bg-primary-100 rounded-xl mx-auto mb-4">
              <i className="ri-user-add-line text-primary-600 text-2xl"></i>
            </div>
            <h1 className="text-2xl font-bold text-foreground-900">{t('class_notes')}</h1>
          </div>

          <div className="mb-8">
            <h2 className="text-xl font-bold text-foreground-900">{t('create_account')}</h2>
            <p className="text-sm text-foreground-400 mt-1">{t('sign_up_to_unlock_all_features')}</p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-foreground-600 mb-1.5">{t('name')}</label>
              <div className="relative">
                <div className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 flex items-center justify-center">
                  <i className="ri-user-line text-foreground-400 text-sm"></i>
                </div>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder={t('your_name')}
                  className="w-full pl-10 pr-4 py-2.5 bg-background-100 border border-background-200 rounded-lg text-sm text-foreground-800 placeholder:text-foreground-300 focus:outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100 transition-all"
                  required
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-foreground-600 mb-1.5">{t('email_address')}</label>
              <div className="relative">
                <div className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 flex items-center justify-center">
                  <i className="ri-mail-line text-foreground-400 text-sm"></i>
                </div>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="your@university.edu.in"
                  className="w-full pl-10 pr-4 py-2.5 bg-background-100 border border-background-200 rounded-lg text-sm text-foreground-800 placeholder:text-foreground-300 focus:outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100 transition-all"
                  required
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-foreground-600 mb-1.5">{t('password')}</label>
              <div className="relative">
                <div className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 flex items-center justify-center">
                  <i className="ri-lock-line text-foreground-400 text-sm"></i>
                </div>
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={t('at_least_6_characters')}
                  className="w-full pl-10 pr-10 py-2.5 bg-background-100 border border-background-200 rounded-lg text-sm text-foreground-800 placeholder:text-foreground-300 focus:outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100 transition-all"
                  required
                  minLength={6}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 w-4 h-4 flex items-center justify-center cursor-pointer"
                >
                  <i className={`${showPassword ? 'ri-eye-off-line' : 'ri-eye-line'} text-foreground-400 text-sm`}></i>
                </button>
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-foreground-600 mb-1.5">{t('confirm_password')}</label>
              <div className="relative">
                <div className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 flex items-center justify-center">
                  <i className="ri-lock-line text-foreground-400 text-sm"></i>
                </div>
                <input
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder={t('re-enter_password')}
                  className={`w-full pl-10 pr-4 py-2.5 bg-background-100 border rounded-lg text-sm text-foreground-800 placeholder:text-foreground-300 focus:outline-none focus:ring-2 transition-all ${
                    confirmPassword && password !== confirmPassword
                      ? 'border-red-300 focus:border-red-400 focus:ring-red-100'
                      : 'border-background-200 focus:border-primary-400 focus:ring-primary-100'
                  }`}
                  required
                />
              </div>
              {confirmPassword && password !== confirmPassword && (
                <p className="text-xs text-red-500 mt-1">{t('the_passwords_don_t_match')}</p>
              )}
            </div>

            <div>
              <label className="block text-xs font-medium text-foreground-600 mb-1.5">{t('email_verification_code')}</label>
              <div className="flex gap-2">
                <div className="relative flex-1">
                  <div className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 flex items-center justify-center">
                    <i className="ri-shield-check-line text-foreground-400 text-sm"></i>
                  </div>
                  <input
                    type="text"
                    inputMode="numeric"
                    value={code}
                    onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                    placeholder={t('6-digit_code')}
                    className="w-full pl-10 pr-4 py-2.5 bg-background-100 border border-background-200 rounded-lg text-sm tracking-widest text-foreground-800 placeholder:text-foreground-300 placeholder:tracking-normal focus:outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100 transition-all"
                    required
                  />
                </div>
                <button
                  type="button"
                  onClick={handleSendCode}
                  disabled={sending || cooldown > 0 || !emailOk}
                  className="px-3 py-2.5 bg-primary-100 text-primary-700 rounded-lg text-xs font-semibold hover:bg-primary-200 transition-colors cursor-pointer whitespace-nowrap disabled:opacity-50 disabled:cursor-not-allowed flex-shrink-0"
                >
                  {sending ? t('sending') : cooldown > 0 ? t('resend_in_n_s', { n: cooldown }) : t('send_code')}
                </button>
              </div>
              <p className="text-[11px] text-foreground-400 mt-1">{t('the_code_will_be_sent_to_the_email_above_and_')}</p>
            </div>

            {info && (
              <p className="text-sm text-primary-600 bg-primary-50 border border-primary-200 rounded-lg px-3 py-2">
                {info}
              </p>
            )}
            {err && (
              <p className="text-sm text-red-500 bg-red-50 border border-red-200 rounded-lg px-3 py-2">
                {err}
              </p>
            )}

            <button
              type="submit"
              disabled={busy}
              className="w-full py-2.5 bg-primary-500 text-background-50 rounded-lg text-sm font-semibold hover:bg-primary-600 transition-colors cursor-pointer whitespace-nowrap disabled:opacity-60 disabled:cursor-not-allowed"
            >
              {busy ? t('signing_up') : t('auth.register')}
            </button>

            <p className="text-center text-sm text-foreground-400">
              {t('already_have_an_account')}{' '}
              <Link
                to={redirect !== '/' ? `/login?redirect=${encodeURIComponent(redirect)}` : '/login'}
                className="text-primary-600 font-medium hover:text-primary-700"
              >
                {t('sign_in_now')}
              </Link>
            </p>
          </form>
        </div>
      </div>
    </div>
  );
}

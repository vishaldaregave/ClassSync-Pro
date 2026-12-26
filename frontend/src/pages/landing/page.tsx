import { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useT } from '@/lib/i18n';

const features = [
  {
    icon: 'ri-mic-line',
    title: 'Real-time Audio Transcription',
    description: 'Instant conversion of lecture audio to text with high accuracy, capturing every key concept without missing a word.',
  },
  {
    icon: 'ri-magic-line',
    title: 'AI Smart Summaries',
    description: 'Generate concise lecture summaries with one click, extracting key concepts and takeaways to speed up revision.',
  },
  {
    icon: 'ri-calendar-check-line',
    title: 'Course Calendar Management',
    description: 'Switch between Year, Month, and Day views to organize all class sessions clearly with color-coded tags.',
  },
  {
    icon: 'ri-share-forward-line',
    title: 'Class Sharing & Collaboration',
    description: 'Easily manage view and edit permissions, share minutes and lecture notes with students and peers.',
  },
  {
    icon: 'ri-price-tag-3-line',
    title: 'Topic & Chapter Tags',
    description: 'Organize lecture notes by topic, subject, or syllabus chapters to quickly find what you need.',
  },
  {
    icon: 'ri-history-line',
    title: 'Revision History',
    description: 'Full version tracking for all lecture notes and summaries, ensuring accuracy and complete peace of mind.',
  },
];

const steps = [
  {
    step: '01',
    icon: 'ri-user-add-line',
    title: 'Create Account',
    description: 'Select instructor or student role and sign up in seconds to start managing your lectures smartly.',
  },
  {
    step: '02',
    icon: 'ri-mic-line',
    title: 'Record Lecture',
    description: 'Start recording during class with real-time live captions and background AI processing.',
  },
  {
    step: '03',
    icon: 'ri-file-text-line',
    title: 'Review & Share',
    description: 'Access AI summaries, flashcards, practice questions, and complete transcripts anytime.',
  },
];

const stats = [
  { value: '98%', label: 'Transcription Accuracy' },
  { value: '17+', label: 'Course Lectures' },
  { value: '3x', label: 'Faster Study Revision' },
  { value: '127+', label: 'Active Students' },
];

export default function LandingPage() {
  const navigate = useNavigate();
  const [scrolled, setScrolled] = useState(false);
  const t = useT();

  useEffect(() => {
    const handleScroll = () => {
      setScrolled(window.scrollY > 20);
    };
    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  return (
    <div className="min-h-screen bg-background-50">
      {/* Navbar */}
      <nav
        className={`fixed top-0 left-0 right-0 z-50 transition-all duration-300 ${
          scrolled
            ? 'bg-background-50/95 backdrop-blur-md border-b border-background-200'
            : 'bg-transparent'
        }`}
      >
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 flex items-center justify-center bg-accent-500 rounded-lg">
              <i className="ri-book-open-line text-background-50 text-lg"></i>
            </div>
            <span className="text-lg font-bold text-foreground-900">{t('class_notes')}</span>
          </div>

          <div className="hidden md:flex items-center gap-6">
            <a href="#features" className="text-sm text-foreground-500 hover:text-foreground-800 transition-colors cursor-pointer whitespace-nowrap">{t('features')}</a>
            <a href="#how-it-works" className="text-sm text-foreground-500 hover:text-foreground-800 transition-colors cursor-pointer whitespace-nowrap">{t('how_it_works')}</a>
            <a href="#cta" className="text-sm text-foreground-500 hover:text-foreground-800 transition-colors cursor-pointer whitespace-nowrap">{t('get_started')}</a>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={() => navigate('/login')}
              className="px-4 py-2 text-sm font-medium text-foreground-700 hover:text-foreground-900 transition-colors cursor-pointer whitespace-nowrap"
            >
              {t('auth.login')}
            </button>
            <button
              onClick={() => navigate('/register')}
              className="px-5 py-2 bg-accent-500 text-background-50 rounded-lg text-sm font-semibold hover:bg-accent-600 transition-colors cursor-pointer whitespace-nowrap"
            >
              {t('sign_up_free')}
            </button>
          </div>
        </div>
      </nav>

      {/* Hero */}
      <section className="relative min-h-[620px] flex items-center overflow-hidden">
        <div className="absolute inset-0">
          <div className="w-full h-full bg-gradient-to-br from-amber-200 via-orange-100 to-rose-100"></div>
          <div className="absolute inset-0 bg-gradient-to-b from-black/45 via-black/30 to-black/50"></div>
        </div>

        <div className="relative z-10 w-full max-w-7xl mx-auto px-6 py-20 md:py-24">
          <div className="max-w-3xl lg:max-w-4xl">
            <div className="inline-flex items-center gap-2 px-4 py-1.5 bg-background-50/20 backdrop-blur-sm rounded-full border border-background-50/20 mb-6">
              <div className="w-2 h-2 rounded-full bg-accent-400 animate-pulse"></div>
              <span className="text-xs font-medium text-background-50/90">{t('newly_launched_for_fall_2026')}</span>
            </div>

            <h1 className="text-4xl md:text-5xl lg:text-6xl font-bold text-background-50 leading-tight mb-5 tracking-tight break-words [overflow-wrap:anywhere]">
              {t('let_every_class')}{' '}
              <span className="inline-block">
                {t('leave_a_clear')}
                <span className="text-accent-300">{t('mark')}</span>
              </span>
            </h1>

            <p className="text-base md:text-lg text-background-50/85 leading-relaxed mb-8 max-w-2xl break-words">
              {t('smart_audio_transcription_ai_summaries_and_ca')}
            </p>

            <div className="flex flex-col sm:flex-row gap-3">
              <button
                onClick={() => navigate('/register')}
                className="px-8 py-3.5 bg-accent-500 text-background-50 rounded-xl text-sm font-semibold hover:bg-accent-600 transition-all cursor-pointer whitespace-nowrap shadow-lg shadow-accent-500/30"
              >
                {t('start_for_free')}
                <i className="ri-arrow-right-line ml-2"></i>
              </button>
              <button
                onClick={() => navigate('/login')}
                className="px-8 py-3.5 bg-background-50/15 backdrop-blur-sm text-background-50 rounded-xl text-sm font-medium hover:bg-background-50/25 transition-all cursor-pointer whitespace-nowrap border border-background-50/20"
              >
                {t('already_have_an_account_log_in_1')}
              </button>
            </div>
          </div>
        </div>

        <div className="absolute bottom-0 left-0 right-0 h-24 bg-gradient-to-t from-background-50 to-transparent"></div>
      </section>

      {/* Stats Bar */}
      <section className="relative -mt-12 z-20 max-w-5xl mx-auto px-6 mb-16">
        <div className="bg-background-50 rounded-2xl border border-background-200 grid grid-cols-2 md:grid-cols-4 divide-x divide-background-100 overflow-hidden">
          {stats.map((stat) => (
            <div key={stat.label} className="px-6 py-5 text-center">
              <p className="text-2xl md:text-3xl font-bold text-foreground-900 mb-0.5">{stat.value}</p>
              <p className="text-xs text-foreground-400">{stat.label}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Features */}
      <section id="features" className="py-16 md:py-20">
        <div className="max-w-7xl mx-auto px-6">
          <div className="text-center mb-12">
            <span className="inline-block px-3 py-1 bg-accent-100 text-accent-700 text-xs font-semibold rounded-full mb-4">
              {t('core_features')}
            </span>
            <h2 className="text-2xl md:text-3xl font-bold text-foreground-900 mb-3">
              {t('an_all-in-one_classroom_management_tool')}
            </h2>
            <p className="text-sm text-foreground-400 max-w-2xl mx-auto leading-relaxed">
              {t('from_audio_transcription_to_ai_summaries_from')}
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
            {features.map((feature) => (
              <div
                key={feature.title}
                className="group bg-background-50 rounded-2xl border border-background-200 p-6 hover:border-accent-200 transition-all duration-300"
              >
                <div className="w-11 h-11 flex items-center justify-center bg-accent-100 rounded-xl mb-4 group-hover:bg-accent-200 transition-colors">
                  <i className={`${feature.icon} text-accent-600 text-xl`}></i>
                </div>
                <h3 className="text-base font-semibold text-foreground-900 mb-2">{feature.title}</h3>
                <p className="text-sm text-foreground-400 leading-relaxed">{feature.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* How it Works */}
      <section id="how-it-works" className="py-16 md:py-20 bg-background-100">
        <div className="max-w-7xl mx-auto px-6">
          <div className="text-center mb-12">
            <span className="inline-block px-3 py-1 bg-primary-100 text-primary-700 text-xs font-semibold rounded-full mb-4">
              {t('three_steps_to_start')}
            </span>
            <h2 className="text-2xl md:text-3xl font-bold text-foreground-900 mb-3">
              {t('three_simple_steps_to_manage_class_efficientl')}
            </h2>
            <p className="text-sm text-foreground-400 max-w-2xl mx-auto leading-relaxed">
              {t('no_complex_setup_sign_up_and_go_putting_techn')}
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            {steps.map((item, idx) => (
              <div key={item.step} className="relative">
                {idx < steps.length - 1 && (
                  <div className="hidden md:block absolute top-12 left-[calc(50%+40px)] w-[calc(100%-80px)] h-px bg-background-300">
                    <div className="absolute right-0 top-1/2 -translate-y-1/2 w-2 h-2 rotate-45 border-t border-r border-background-300"></div>
                  </div>
                )}
                <div className="text-center">
                  <span className="inline-block text-5xl font-bold text-background-200 mb-4">
                    {item.step}
                  </span>
                  <div className="w-14 h-14 flex items-center justify-center bg-primary-100 rounded-2xl mx-auto mb-4">
                    <i className={`${item.icon} text-primary-600 text-2xl`}></i>
                  </div>
                  <h3 className="text-base font-semibold text-foreground-900 mb-2">{item.title}</h3>
                  <p className="text-sm text-foreground-400 leading-relaxed">{item.description}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section id="cta" className="py-16 md:py-20 relative overflow-hidden">
        <div className="absolute inset-0">
          <div className="w-full h-full bg-gradient-to-br from-amber-200 via-orange-100 to-rose-100"></div>
          <div className="absolute inset-0 bg-gradient-to-r from-accent-600/90 via-accent-500/80 to-accent-600/90"></div>
        </div>

        <div className="relative z-10 max-w-3xl mx-auto px-6 text-center">
          <h2 className="text-2xl md:text-3xl font-bold text-background-50 mb-4">
            {t('ready_to_boost_your_classroom_efficiency')}
          </h2>
          <p className="text-sm text-background-50/85 mb-8 leading-relaxed max-w-2xl mx-auto">
            {t('sign_up_for_class_notes_now_and_try_smart_tra')}
          </p>
          <div className="flex flex-col sm:flex-row gap-3 justify-center">
            <button
              onClick={() => navigate('/register')}
              className="px-8 py-3.5 bg-background-50 text-accent-600 rounded-xl text-sm font-semibold hover:bg-background-100 transition-all cursor-pointer whitespace-nowrap shadow-lg"
            >
              {t('sign_up_free_and_start_now')}
            </button>
            <button
              onClick={() => navigate('/login')}
              className="px-8 py-3.5 bg-transparent text-background-50 rounded-xl text-sm font-medium border border-background-50/30 hover:bg-background-50/10 transition-all cursor-pointer whitespace-nowrap"
            >
              {t('already_have_an_account_log_in')}
            </button>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="bg-background-100 border-t border-background-200 py-10">
        <div className="max-w-7xl mx-auto px-6">
          <div className="flex flex-col md:flex-row justify-between items-center gap-6">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 flex items-center justify-center bg-accent-500 rounded-lg">
                <i className="ri-book-open-line text-background-50"></i>
              </div>
              <span className="text-sm font-semibold text-foreground-800">{t('class_notes')}</span>
            </div>

            <div className="flex items-center gap-6">
              <a href="#features" className="text-xs text-foreground-400 hover:text-foreground-600 transition-colors cursor-pointer whitespace-nowrap">{t('features')}</a>
              <a href="#how-it-works" className="text-xs text-foreground-400 hover:text-foreground-600 transition-colors cursor-pointer whitespace-nowrap">{t('how_it_works')}</a>
              <Link to="/login" className="text-xs text-foreground-400 hover:text-foreground-600 transition-colors cursor-pointer whitespace-nowrap">{t('auth.login')}</Link>
              <Link to="/register" className="text-xs text-foreground-400 hover:text-foreground-600 transition-colors cursor-pointer whitespace-nowrap">{t('auth.register')}</Link>
            </div>

            <p className="text-xs text-foreground-300">
              &copy; 2026 {t('class_notes')}. All rights reserved.
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}

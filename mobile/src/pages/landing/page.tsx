import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';

const features = [
  {
    icon: 'ri-mic-line',
    title: 'Real-Time Speech Transcription',
    description: 'Instantly turn class audio into text with multilingual speech recognition at up to 98% accuracy — never miss a key point.',
  },
  {
    icon: 'ri-magic-line',
    title: 'AI smart summary',
    description: 'Generate a summary of class highlights in one click, auto-extracting key concepts and conclusions to make review 3x faster.',
  },
  {
    icon: 'ri-calendar-check-line',
    title: 'Course calendar management',
    description: 'Switch freely between year/month/day views, browse all lessons by date, and tell chapters apart by color at a glance.',
  },
  {
    icon: 'ri-share-forward-line',
    title: 'Teacher–student collaboration',
    description: 'Teachers flexibly set view and edit permissions, students can comment and interact, building an effective learning community.',
  },
  {
    icon: 'ri-price-tag-3-line',
    title: 'Chapter tag classification',
    description: 'Auto-categorize by chapter — from introduction to sorting, seven modules — to quickly find the content you want.',
  },
  {
    icon: 'ri-history-line',
    title: 'Edit history tracking',
    description: 'Every edit is recorded, with version comparison and rollback, keeping class notes accurate and complete.',
  },
];

const steps = [
  {
    step: '01',
    icon: 'ri-user-add-line',
    title: 'Create account',
    description: 'Choose the teacher or student role, register in 30 seconds, and start your smart classroom journey right away.',
  },
  {
    step: '02',
    icon: 'ri-mic-line',
    title: 'Record the class',
    description: 'Start recording during class; the system transcribes in real time while AI analyzes key content simultaneously.',
  },
  {
    step: '03',
    icon: 'ri-file-text-line',
    title: 'Review and share',
    description: 'After class, view the AI summary and full transcript, and share with students in one click so knowledge is never lost.',
  },
];

const stats = [
  { value: '98%', label: 'Transcription accuracy' },
  { value: '17+', label: 'Course records' },
  { value: '3x', label: 'Review efficiency boost' },
  { value: '127+', label: 'Active students' },
];

export default function LandingPage() {
  const navigate = useNavigate();
  const [scrolled, setScrolled] = useState(false);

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
        <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 flex items-center justify-center bg-accent-500 rounded-lg">
              <i className="ri-book-open-line text-background-50 text-lg"></i>
            </div>
            <span className="text-lg font-bold text-foreground-900">ClassSync</span>
          </div>

          <div className="hidden md:flex items-center gap-6">
            <a href="#features" className="text-sm text-foreground-500 hover:text-foreground-800 transition-colors cursor-pointer whitespace-nowrap">Features</a>
            <a href="#how-it-works" className="text-sm text-foreground-500 hover:text-foreground-800 transition-colors cursor-pointer whitespace-nowrap">How it works</a>
            <a href="#cta" className="text-sm text-foreground-500 hover:text-foreground-800 transition-colors cursor-pointer whitespace-nowrap">Get started</a>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={() => navigate('/login')}
              className="px-4 py-2 text-sm font-medium text-foreground-700 hover:text-foreground-900 transition-colors cursor-pointer whitespace-nowrap"
            >
              Sign in
            </button>
            <button
              onClick={() => navigate('/register')}
              className="px-5 py-2 bg-accent-500 text-background-50 rounded-lg text-sm font-semibold hover:bg-accent-600 transition-colors cursor-pointer whitespace-nowrap"
            >
              Sign up free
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

        <div className="relative z-10 w-full max-w-6xl mx-auto px-6 py-20 md:py-24">
          <div className="max-w-2xl">
            <div className="inline-flex items-center gap-2 px-4 py-1.5 bg-background-50/20 backdrop-blur-sm rounded-full border border-background-50/20 mb-6">
              <div className="w-2 h-2 rounded-full bg-accent-400 animate-pulse"></div>
              <span className="text-xs font-medium text-background-50/90">Newly launched for Fall 2026</span>
            </div>

            <h1 className="text-4xl md:text-5xl lg:text-6xl font-bold text-background-50 leading-tight mb-5">
              Let every class
              <br />
              leave a clear
              <span className="text-accent-300">mark</span>
            </h1>

            <p className="text-base md:text-lg text-background-50/75 leading-relaxed mb-8 max-w-lg">
              Smart audio transcription, AI summaries, and calendar course management — Class Notes helps you efficiently capture, organize, and share the best of every class.
            </p>

            <div className="flex flex-col sm:flex-row gap-3">
              <button
                onClick={() => navigate('/register')}
                className="px-8 py-3.5 bg-accent-500 text-background-50 rounded-xl text-sm font-semibold hover:bg-accent-600 transition-all cursor-pointer whitespace-nowrap shadow-lg shadow-accent-500/30"
              >
                Start for free
                <i className="ri-arrow-right-line ml-2"></i>
              </button>
              <button
                onClick={() => navigate('/login')}
                className="px-8 py-3.5 bg-background-50/15 backdrop-blur-sm text-background-50 rounded-xl text-sm font-medium hover:bg-background-50/25 transition-all cursor-pointer whitespace-nowrap border border-background-50/20"
              >
                Already have an account? Log in
              </button>
            </div>
          </div>
        </div>

        <div className="absolute bottom-0 left-0 right-0 h-24 bg-gradient-to-t from-background-50 to-transparent"></div>
      </section>

      {/* Stats Bar */}
      <section className="relative -mt-12 z-20 max-w-4xl mx-auto px-6 mb-16">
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
        <div className="max-w-6xl mx-auto px-6">
          <div className="text-center mb-12">
            <span className="inline-block px-3 py-1 bg-accent-100 text-accent-700 text-xs font-semibold rounded-full mb-4">
              Core features
            </span>
            <h2 className="text-2xl md:text-3xl font-bold text-foreground-900 mb-3">
              An all-in-one classroom management tool
            </h2>
            <p className="text-sm text-foreground-400 max-w-lg mx-auto">
              From audio transcription to AI summaries, from calendar views to shared collaboration — covering every step of class notes from creation to consumption.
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
        <div className="max-w-6xl mx-auto px-6">
          <div className="text-center mb-12">
            <span className="inline-block px-3 py-1 bg-primary-100 text-primary-700 text-xs font-semibold rounded-full mb-4">
              Three steps to start
            </span>
            <h2 className="text-2xl md:text-3xl font-bold text-foreground-900 mb-3">
              Three simple steps to manage class efficiently
            </h2>
            <p className="text-sm text-foreground-400 max-w-lg mx-auto">
              No complex setup — sign up and go, putting technology truly at the service of teaching.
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

        <div className="relative z-10 max-w-2xl mx-auto px-6 text-center">
          <h2 className="text-2xl md:text-3xl font-bold text-background-50 mb-4">
            Ready to boost your classroom efficiency?
          </h2>
          <p className="text-sm text-background-50/75 mb-8 leading-relaxed">
            Sign up for Class Notes now and try smart transcription and AI summaries for free. No credit card required.
          </p>
          <div className="flex flex-col sm:flex-row gap-3 justify-center">
            <button
              onClick={() => navigate('/register')}
              className="px-8 py-3.5 bg-background-50 text-accent-600 rounded-xl text-sm font-semibold hover:bg-background-100 transition-all cursor-pointer whitespace-nowrap shadow-lg"
            >
              Sign up free and start now
            </button>
            <button
              onClick={() => navigate('/login')}
              className="px-8 py-3.5 bg-transparent text-background-50 rounded-xl text-sm font-medium border border-background-50/30 hover:bg-background-50/10 transition-all cursor-pointer whitespace-nowrap"
            >
              Already have an account? Log in
            </button>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="bg-background-100 border-t border-background-200 py-10">
        <div className="max-w-6xl mx-auto px-6">
          <div className="flex flex-col md:flex-row justify-between items-center gap-6">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 flex items-center justify-center bg-accent-500 rounded-lg">
                <i className="ri-book-open-line text-background-50"></i>
              </div>
              <span className="text-sm font-semibold text-foreground-800">ClassSync</span>
            </div>

            <div className="flex items-center gap-6">
              <a href="#features" className="text-xs text-foreground-400 hover:text-foreground-600 transition-colors cursor-pointer whitespace-nowrap">Features</a>
              <a href="#how-it-works" className="text-xs text-foreground-400 hover:text-foreground-600 transition-colors cursor-pointer whitespace-nowrap">How it works</a>
              <a href="/login" className="text-xs text-foreground-400 hover:text-foreground-600 transition-colors cursor-pointer whitespace-nowrap">Sign in</a>
              <a href="/register" className="text-xs text-foreground-400 hover:text-foreground-600 transition-colors cursor-pointer whitespace-nowrap">Sign up</a>
            </div>

            <p className="text-xs text-foreground-300">
              &copy; 2026 ClassSync. All rights reserved.
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}
import { Features } from '@/components/landing/Features';
import { FinalCta } from '@/components/landing/FinalCta';
import { Footer } from '@/components/landing/Footer';
import { FlowSection } from '@/components/landing/FlowSection';
import { Header } from '@/components/landing/Header';
import { Hero } from '@/components/landing/Hero';
import { LogoMarquee } from '@/components/landing/LogoMarquee';
import { Metrics } from '@/components/landing/Metrics';
import { Showcase } from '@/components/landing/Showcase';

export default function HomePage() {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-50">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[100] focus:rounded-lg focus:bg-gold-400 focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-slate-950"
      >
        Skip to content
      </a>

      <Header />

      <main id="main">
        <Hero />
        <LogoMarquee />
        <Metrics />
        <Features />
        <Showcase />
        <FlowSection />
        <FinalCta />
      </main>

      <Footer />
    </div>
  );
}

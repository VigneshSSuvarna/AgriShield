import { useEffect, useState } from 'react'
import './landing.css'
import { useReducedMotion } from './hooks/useReducedMotion'
import { Header } from './components/Header'
import { Hero } from './components/Hero'
import { Manifesto } from './components/Manifesto'
import { FeatureTabs } from './components/FeatureTabs'
import { CapabilityList } from './components/CapabilityList'
import { SplitShowcase } from './components/SplitShowcase'
import { HowItWorks } from './components/HowItWorks'
import { CropsMarquee } from './components/CropsMarquee'
import { CtaTiles } from './components/CtaTiles'
import { Footer } from './components/Footer'
import { MotionToggle } from './components/MotionToggle'

export default function LandingPage({ onGetStarted }) {
  const [motionPaused, setMotionPaused] = useState(false)
  const reducedMotion = useReducedMotion(motionPaused)

  useEffect(() => {
    if (reducedMotion) {
      document.documentElement.classList.remove('ag-smooth-scroll')
      return undefined
    }
    document.documentElement.classList.add('ag-smooth-scroll')
    return () => {
      document.documentElement.classList.remove('ag-smooth-scroll')
    }
  }, [reducedMotion])

  return (
    <div
      className="ag-landing"
      data-motion={reducedMotion ? 'paused' : 'active'}
    >
      <a
        href="#ag-main-content"
        onClick={(e) => {
          e.preventDefault()
          document
            .getElementById('ag-main-content')
            ?.scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth' })
        }}
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded focus:bg-accent focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-card"
      >
        Skip to content
      </a>

      <Header onGetStarted={onGetStarted} reducedMotion={reducedMotion} />

      <main id="ag-main-content">
        <Hero onGetStarted={onGetStarted} reducedMotion={reducedMotion} />
        <Manifesto reducedMotion={reducedMotion} />
        <FeatureTabs reducedMotion={reducedMotion} />
        <CapabilityList reducedMotion={reducedMotion} />
        <SplitShowcase reducedMotion={reducedMotion} />
        <HowItWorks reducedMotion={reducedMotion} />
        <CropsMarquee reducedMotion={reducedMotion} />
        <CtaTiles onGetStarted={onGetStarted} reducedMotion={reducedMotion} />
      </main>

      <Footer onGetStarted={onGetStarted} reducedMotion={reducedMotion} />

      <MotionToggle
        paused={motionPaused}
        onToggle={() => setMotionPaused((prev) => !prev)}
      />
    </div>
  )
}

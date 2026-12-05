import Lenis from 'lenis'
import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'

/**
 * Smooth scrolling for long pages via Lenis. Disabled for users who prefer
 * reduced motion. Elements marked `data-lenis-prevent` (dialogs, nested
 * scrollers such as the calendar) keep native scrolling. Touch scrolling is
 * left native (Lenis' default `syncTouch: false`).
 */
export function SmoothScroll() {
  const reduce = useReducedMotion()
  useEffect(() => {
    if (reduce) return undefined
    const lenis = new Lenis({ duration: 1.0, smoothWheel: true, anchors: false })
    let raf
    const loop = (time) => { lenis.raf(time); raf = requestAnimationFrame(loop) }
    raf = requestAnimationFrame(loop)
    return () => { cancelAnimationFrame(raf); lenis.destroy() }
  }, [reduce])
  return null
}

/** Subtle fade/slide entrance keyed by route. */
export function PageTransition({ children }) {
  const reduce = useReducedMotion()
  const { pathname } = useLocation()
  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.div
        key={pathname}
        initial={reduce ? false : { opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        exit={reduce ? { opacity: 1 } : { opacity: 0, y: -6 }}
        transition={{ duration: reduce ? 0 : 0.22, ease: 'easeOut' }}
      >
        {children}
      </motion.div>
    </AnimatePresence>
  )
}

/** Staggered reveal for lists of cards. */
export function Reveal({ children, delay = 0, className }) {
  const reduce = useReducedMotion()
  return (
    <motion.div className={className} initial={reduce ? false : { opacity: 0, y: 14 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: '-30px' }} transition={{ duration: 0.35, delay: reduce ? 0 : delay }}>
      {children}
    </motion.div>
  )
}

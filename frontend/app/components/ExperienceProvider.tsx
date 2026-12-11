'use client';
import {MotionConfig} from 'framer-motion';
export default function ExperienceProvider({children}:{children:React.ReactNode}){return <MotionConfig reducedMotion="user" transition={{duration:.3,ease:[.22,1,.36,1]}}>{children}</MotionConfig>}

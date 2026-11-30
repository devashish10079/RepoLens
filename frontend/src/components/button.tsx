import { Slot } from '@radix-ui/react-slot'
import { cva } from 'class-variance-authority'
import { clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'
import type { ComponentProps } from 'react'

const variants = cva('button', {
  variants: { variant: { primary: 'button-primary', secondary: 'button-secondary', ghost: 'button-ghost' } },
  defaultVariants: { variant: 'secondary' },
})

type Props = ComponentProps<'button'> & { asChild?: boolean; variant?: 'primary' | 'secondary' | 'ghost' }

export function Button({ asChild, variant, className, ...props }: Props) {
  const Component = asChild ? Slot : 'button'
  return <Component className={twMerge(clsx(variants({ variant }), className))} {...props} />
}

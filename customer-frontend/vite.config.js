import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'
import tailwindcss from 'tailwindcss'
import autoprefixer from 'autoprefixer'

function requireRecaptchaSiteKey(mode, env) {
  return {
    name: 'require-recaptcha-site-key',
    configResolved(config) {
      if (mode === 'development' || config.command !== 'build') return
      const siteKey = (env.VITE_RECAPTCHA_SITE_KEY || '').trim()
      if (!siteKey) {
        throw new Error(
          'VITE_RECAPTCHA_SITE_KEY is required for production builds. '
          + 'Add the Google reCAPTCHA v2 site key before deploying the customer frontend.',
        )
      }
    },
  }
}

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')

  return {
    base: './',
    plugins: [react(), requireRecaptchaSiteKey(mode, env)],
    css: {
      postcss: {
        plugins: [tailwindcss, autoprefixer],
      },
    },
  }
})

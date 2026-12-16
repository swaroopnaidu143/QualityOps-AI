import js from '@eslint/js'
import { defineConfig } from 'eslint/config'
import ts from 'typescript-eslint'
import hooks from 'eslint-plugin-react-hooks'
import globals from 'globals'

export default defineConfig([
  { ignores: ['dist/**', 'node_modules/**'] },
  { files: ['src/**/*.{ts,tsx}', 'vite.config.ts'], extends: [js.configs.recommended, ts.configs.recommended],
    languageOptions: { globals: globals.browser },
    plugins: { 'react-hooks': hooks },
    rules: { 'react-hooks/rules-of-hooks': 'error', 'react-hooks/exhaustive-deps': 'warn' } },
])

// @vitest-environment jsdom
import { ptBR } from '@clerk/localizations'
import { describe, expect, it, vi } from 'vitest'

const clerkProvider = vi.fn((_props: Record<string, unknown>) => null)

vi.mock('@clerk/react', () => ({
  ClerkProvider: clerkProvider,
  useAuth: vi.fn(),
  Show: () => null,
  SignIn: () => null,
  SignInButton: () => null,
  SignUpButton: () => null,
  UserButton: () => null,
}))

describe('main', () => {
  it('configura o Clerk em pt-BR', async () => {
    vi.stubEnv('VITE_CLERK_PUBLISHABLE_KEY', 'pk_test_exemplo')
    document.body.innerHTML = '<div id="app"></div>'

    await import('./main')

    await vi.waitFor(() => expect(clerkProvider).toHaveBeenCalled())
    expect(clerkProvider.mock.calls[0][0].localization).toBe(ptBR)
    expect(ptBR.locale).toBe('pt-BR')
  })
})

import { ptBR } from '@clerk/localizations'
import { describe, expect, it } from 'vitest'

// Textos principais das telas dos critérios de aceite: login, cadastro e menu do usuário
describe('tradução pt-BR do Clerk', () => {
  it.each([
    ['login: título', ptBR.signIn?.start?.title, 'Entrar'],
    ['login: senha', ptBR.signIn?.password?.title, 'Insira sua senha'],
    ['cadastro: título', ptBR.signUp?.start?.title, 'Criar sua conta'],
    ['cadastro: código', ptBR.signUp?.emailCode?.title, 'Verifique seu e-mail'],
    ['menu: conta', ptBR.userButton?.action__manageAccount, 'Gerenciar conta'],
    ['menu: sair', ptBR.userButton?.action__signOut, 'Sair'],
    ['botão do formulário', ptBR.formButtonPrimary, 'Continuar'],
  ])('%s', (_tela, texto, esperado) => {
    expect(texto).toBe(esperado)
  })
})

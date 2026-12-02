import type { ReactElement } from 'react'
import { describe, expect, it, vi } from 'vitest'

const hookHarness = {
  instances: new Map<string, { hookCount: number; renderCount: number }>(),
  activeInstance: null as { hookCount: number; renderCount: number } | null,
  currentHookIndex: 0,

  startRender(instanceId: string) {
    this.currentHookIndex = 0
    let instance = this.instances.get(instanceId)
    if (!instance) {
      instance = { hookCount: 0, renderCount: 0 }
      this.instances.set(instanceId, instance)
    }
    this.activeInstance = instance
    instance.renderCount++
  },

  recordHook() {
    this.currentHookIndex++
    if (this.activeInstance && this.activeInstance.renderCount > 1) {
      if (this.currentHookIndex > this.activeInstance.hookCount) {
        throw new Error('Rendered more hooks than during the previous render.')
      }
    }
  },

  endRender() {
    if (this.activeInstance) {
      if (this.activeInstance.renderCount > 1 && this.currentHookIndex < this.activeInstance.hookCount) {
        throw new Error('Rendered fewer hooks than during the previous render.')
      }
      this.activeInstance.hookCount = this.currentHookIndex
      this.activeInstance = null
    }
  },

  reset() {
    this.instances.clear()
    this.activeInstance = null
    this.currentHookIndex = 0
  },
}

vi.mock('react', async () => {
  const actual = await vi.importActual<typeof import('react')>('react')
  return {
    ...actual,
    useMemo: (factory: () => unknown) => {
      hookHarness.recordHook()
      return factory()
    },
  }
})

import PlotlyChart from './PlotlyChart'

type TestElement = { type: unknown; props?: Record<string, unknown> }

function elementosDentro(valor: unknown): TestElement[] {
  if (Array.isArray(valor)) return valor.flatMap(elementosDentro)
  if (!valor || typeof valor !== 'object' || !('type' in valor)) return []
  const elemento = valor as TestElement
  return [elemento, ...elementosDentro(elemento.props?.children)]
}

function textoDentro(valor: unknown): string {
  if (typeof valor === 'string' || typeof valor === 'number') return String(valor)
  if (Array.isArray(valor)) return valor.map(textoDentro).join('')
  if (!valor || typeof valor !== 'object' || !('type' in valor)) return ''
  return textoDentro((valor as TestElement).props?.children)
}

function elementoComAtributo(arvore: unknown, tipo: string, atributo: string, valor: string): TestElement {
  const encontrado = elementosDentro(arvore).find((elemento) => elemento.type === tipo && elemento.props?.[atributo] === valor)
  if (!encontrado) throw new Error(`Elemento ${tipo}[${atributo}=${valor}] ausente`)
  return encontrado
}

describe('PlotlyChart', () => {
  it('expõe labels e valores de gráficos de pizza no fallback acessível', () => {
    const arvore = PlotlyChart({
      figJson: JSON.stringify({
        data: [{ type: 'pie', name: 'Investimento', labels: ['Equipamento', 'Mão de obra'], values: [100, 50] }],
        layout: { title: { text: 'Composição do investimento' }, annotations: [{ text: 'Total' }] },
      }),
    })

    const secao = elementoComAtributo(arvore, 'section', 'aria-label', 'Composição do investimento')
    const tabela = elementosDentro(arvore).find((elemento) => elemento.type === 'table')

    expect(textoDentro(secao)).toContain('2 ponto(s) de dados em Composição do investimento')
    expect(textoDentro(secao)).toContain('Equipamento')
    expect(textoDentro(secao)).toContain('Mão de obra')
    expect(textoDentro(secao)).toContain('100')
    expect(textoDentro(secao)).toContain('Total')
    expect(tabela).toBeDefined()
    expect(textoDentro(tabela)).toContain('Dados de Composição do investimento')
  })

  it('converte categorias e unidades de barras horizontais em descrição e tabela', () => {
    const arvore = PlotlyChart({
      figJson: JSON.stringify({
        data: [{ type: 'bar', orientation: 'h', name: 'Custos', y: ['Equipe', 'Infraestrutura'], x: [3200, 1800] }],
        layout: { title: 'Custos por categoria', xaxis: { title: 'R$' }, yaxis: { title: { text: 'Categoria' } } },
      }),
    })

    const secao = elementoComAtributo(arvore, 'section', 'aria-label', 'Custos por categoria')
    const texto = textoDentro(secao)

    expect(texto).toContain('2 ponto(s) de dados em Custos por categoria, unidade: R$ / Categoria')
    expect(texto).toContain('Equipe')
    expect(texto).toContain('Infraestrutura')
    expect(texto).toContain('3200')
    expect(texto).toContain('1800')
    expect(texto).toContain('Valor (R$ / Categoria)')
  })

  it('mostra alerta para JSON inválido sem tentar montar o gráfico', () => {
    const arvore = PlotlyChart({ figJson: '{ inválido' }) as unknown as ReactElement

    const alerta = elementoComAtributo(arvore, 'div', 'role', 'alert')

    expect(textoDentro(alerta)).toBe('Não foi possível exibir este gráfico.')
    expect(elementosDentro(arvore).find((elemento) => elemento.type === 'table')).toBeUndefined()
  })

  it('preserva a ordem e quantidade de hooks na transição inválido -> válido (Rules of Hooks)', () => {
    hookHarness.reset()
    const instanceId = 'plotly-transicao-invalido-valido'
    const jsonInvalido = '{ json quebrado'
    const jsonValido = JSON.stringify({
      data: [{ type: 'bar', name: 'Custos', x: ['A', 'B'], y: [10, 20] }],
      layout: { title: 'Gráfico de Teste' },
    })

    // 1. Renderizar com figJson inválido
    hookHarness.startRender(instanceId)
    const renderInvalido = PlotlyChart({ figJson: jsonInvalido }) as unknown as ReactElement
    hookHarness.endRender()

    const alerta = elementoComAtributo(renderInvalido, 'div', 'role', 'alert')
    expect(textoDentro(alerta)).toBe('Não foi possível exibir este gráfico.')

    // 2. Rerenderizar o MESMO componente com figJson válido
    // Em caso de violação de Rules of Hooks, uma exceção seria lançada aqui
    hookHarness.startRender(instanceId)
    const renderValido = PlotlyChart({ figJson: jsonValido }) as unknown as ReactElement
    hookHarness.endRender()

    // 3. Confirmar que nenhuma exceção ocorreu e a estrutura esperada é renderizada
    const secao = elementoComAtributo(renderValido, 'section', 'aria-label', 'Gráfico de Teste')
    expect(textoDentro(secao)).toContain('2 ponto(s) de dados em Gráfico de Teste')
    const tabela = elementosDentro(renderValido).find((elemento) => elemento.type === 'table')
    expect(tabela).toBeDefined()
    expect(textoDentro(tabela)).toContain('Dados de Gráfico de Teste')
  })

  it('preserva a ordem e quantidade de hooks no ciclo válido -> inválido -> válido', () => {
    hookHarness.reset()
    const instanceId = 'plotly-ciclo-completo'
    const jsonInvalido = 'invalido'
    const jsonValido1 = JSON.stringify({
      data: [{ type: 'scatter', name: 'Serie 1', x: [1], y: [100] }],
      layout: { title: 'Gráfico Inicial' },
    })
    const jsonValido2 = JSON.stringify({
      data: [{ type: 'scatter', name: 'Serie 2', x: [2], y: [200] }],
      layout: { title: 'Gráfico Recuperado' },
    })

    // Render 1: Válido
    hookHarness.startRender(instanceId)
    const r1 = PlotlyChart({ figJson: jsonValido1 }) as unknown as ReactElement
    hookHarness.endRender()
    expect(textoDentro(elementoComAtributo(r1, 'section', 'aria-label', 'Gráfico Inicial'))).toContain('Gráfico Inicial')

    // Render 2: Inválido
    hookHarness.startRender(instanceId)
    const r2 = PlotlyChart({ figJson: jsonInvalido }) as unknown as ReactElement
    hookHarness.endRender()
    expect(textoDentro(elementoComAtributo(r2, 'div', 'role', 'alert'))).toBe('Não foi possível exibir este gráfico.')

    // Render 3: Válido novamente
    hookHarness.startRender(instanceId)
    const r3 = PlotlyChart({ figJson: jsonValido2 }) as unknown as ReactElement
    hookHarness.endRender()
    expect(textoDentro(elementoComAtributo(r3, 'section', 'aria-label', 'Gráfico Recuperado'))).toContain('Gráfico Recuperado')
  })
})

import { beforeEach, describe, expect, it, vi } from 'vitest'

const harness = vi.hoisted(() => ({
  states: [] as unknown[],
  refs: [] as Array<{ current: unknown }>,
  stateCursor: 0,
  refCursor: 0,
  effectRan: false,
  usuario: { papel: 'admin' },
  navigate: vi.fn(),
  get: vi.fn(),
  post: vi.fn(),
  postForm: vi.fn(),
}))

vi.mock('react', () => ({
  useState<T>(initial: T) {
    const index = harness.stateCursor++
    if (!(index in harness.states)) harness.states[index] = initial
    const setState = (next: T | ((previous: T) => T)) => {
      harness.states[index] = typeof next === 'function'
        ? (next as (previous: T) => T)(harness.states[index] as T)
        : next
    }
    return [harness.states[index] as T, setState]
  },
  useRef<T>(initial: T) {
    const index = harness.refCursor++
    if (!(index in harness.refs)) harness.refs[index] = { current: initial }
    return harness.refs[index] as { current: T }
  },
  useEffect(effect: () => void, _dependencies?: readonly unknown[]) {
    if (!harness.effectRan) {
      harness.effectRan = true
      effect()
    }
  },
  useMemo<T>(factory: () => T) { return factory() },
}))

vi.mock('react-router-dom', () => ({ useNavigate: () => harness.navigate }))
vi.mock('../lib/auth', () => ({ useAuth: () => ({ usuario: harness.usuario }) }))
vi.mock('../lib/api', () => ({ api: {
  get: (...args: unknown[]) => harness.get(...args),
  post: (...args: unknown[]) => harness.post(...args),
  postForm: (...args: unknown[]) => harness.postForm(...args),
} }))
vi.mock('../components/AppShell', () => ({ default: ({ children, acoes }: Props) => ({ type: 'shell', props: { children: [acoes, children] } }) }))
vi.mock('../components/ui/Modal', () => ({ default: ({ children }: Props) => ({ type: 'modal', props: { children } }) }))
vi.mock('../components/ui/Botao', () => ({ default: ({ children, ...props }: Props) => ({ type: 'button', props: { ...props, children } }) }))
vi.mock('../components/KpiCard', () => ({ default: () => null }))
vi.mock('../components/ProjetoLoading', () => ({ ProjetosCarregando: () => null }))

import ProjetosPage from './ProjetosPage'

type Props = Record<string, any>
type Element = { type: unknown; props: Props }

function reiniciar() {
  harness.states = []
  harness.refs = []
  harness.stateCursor = 0
  harness.refCursor = 0
  harness.effectRan = false
  harness.usuario = { papel: 'admin' }
  harness.navigate.mockReset()
  harness.get.mockReset().mockImplementation((path: string) => Promise.resolve(path === '/api/users'
    ? [{ id: 31, nome: 'Cliente Um', username: 'cliente1', papel: 'cliente' }]
    : []))
  harness.post.mockReset().mockResolvedValue({ id: 41 })
  harness.postForm.mockReset().mockResolvedValue({ id: 42 })
}

function rawRender(): Element {
  harness.stateCursor = 0
  harness.refCursor = 0
  return ProjetosPage() as unknown as Element
}

function expand(value: unknown): Element[] {
  if (Array.isArray(value)) return value.flatMap(expand)
  if (!value || typeof value !== 'object' || !('type' in value)) return []
  const element = value as Element
  if (typeof element.type === 'function') {
    return expand((element.type as (props: Props) => unknown)(element.props))
  }
  if (element.type === 'input' && element.props.ref && typeof element.props.ref === 'object') {
    ;(element.props.ref as { current: unknown }).current = { click: vi.fn() }
  }
  return [element, ...expand(element.props.children)]
}

function render() { return expand(rawRender()) }
function textValue(content: unknown): string {
  if (typeof content === 'string' || typeof content === 'number') return String(content)
  if (Array.isArray(content)) return content.map(textValue).join('')
  if (!content || typeof content !== 'object' || !('type' in content)) return ''
  return textValue((content as Element).props.children)
}
function text(element: Element): string {
  return textValue(element.props.children)
}
function find(elements: Element[], predicate: (element: Element) => boolean) {
  const result = elements.find(predicate)
  if (!result) throw new Error('Elemento não encontrado')
  return result
}
function byLabel(elements: Element[], label: string) {
  return find(elements, (element) => element.props['aria-label'] === label)
}
function button(elements: Element[], label: string) {
  const result = elements.find((element) => element.type === 'button' && text(element).includes(label))
  if (!result) throw new Error(`Button ${label} not found: ${elements.map((element) => `${String(element.type)}:${text(element)}`).join(' | ')}`)
  return result
}
function click(element: Element) { element.props.onClick?.({ preventDefault: vi.fn(), stopPropagation: vi.fn() }) }
function file(name: string, size = 100) { return new File([new Uint8Array(size)], name) }
function choose(elements: Element[], picked: File, inputLabel = 'Selecionar planilha .xlsx') {
  byLabel(elements, inputLabel).props.onChange({ target: { files: [picked] }, currentTarget: { value: 'x' } })
}
function resolveFileForm(form: FormData) {
  return {
    arquivo: form.get('arquivo'),
    nome: form.get('nome'),
    cliente: form.get('cliente'),
    cliente_usuario_id: form.get('cliente_usuario_id'),
  }
}

describe('ProjetosPage — criação com planilha opcional', () => {
  beforeEach(reiniciar)

  it('cria sem XLSX via JSON e mantém metadados do projeto', async () => {
    const elements = render()
    click(button(elements, 'Novo projeto'))
    let modal = render()
    byLabel(modal, 'Nome do projeto').props.onChange({ target: { value: '  Projeto vazio  ' } })
    byLabel(modal, 'Cliente (opcional)').props.onChange({ target: { value: '  Cliente Alfa ' } })
    byLabel(modal, 'Acesso do cliente (opcional)').props.onChange({ target: { value: '31' } })
    click(button(render(), 'Salvar'))

    expect(harness.post).toHaveBeenCalledWith('/api/projetos', {
      nome: 'Projeto vazio', cliente: 'Cliente Alfa', cliente_usuario_id: 31,
    })
    await Promise.resolve()
    expect(harness.navigate).toHaveBeenCalledWith('/projetos/41/dados')
  })

  it('exibe erro visível para nome obrigatório e não envia', () => {
    click(button(render(), 'Novo projeto'))
    click(button(render(), 'Salvar'))
    expect(find(render(), (element) => element.props.role === 'alert').props.children).toBe('Informe o nome do projeto.')
    expect(harness.post).not.toHaveBeenCalled()
    expect(harness.postForm).not.toHaveBeenCalled()
  })

  it('só envia no Salvar, usa multipart com arquivo e metadados exatos e navega após sucesso', async () => {
    let complete!: (value: { id: number }) => void
    harness.postForm.mockReturnValue(new Promise((resolve) => { complete = resolve }))
    click(button(render(), 'Novo projeto'))
    let modal = render()
    byLabel(modal, 'Nome do projeto').props.onChange({ target: { value: '  Importação  ' } })
    byLabel(modal, 'Cliente (opcional)').props.onChange({ target: { value: '  Cliente Alfa  ' } })
    byLabel(modal, 'Acesso do cliente (opcional)').props.onChange({ target: { value: '31' } })
    const upload = file('modelo.xlsx')
    choose(modal, upload)

    expect(harness.postForm).not.toHaveBeenCalled()
    expect(harness.navigate).not.toHaveBeenCalled()
    click(button(render(), 'Salvar'))
    expect(harness.postForm).toHaveBeenCalledTimes(1)
    const [path, form] = harness.postForm.mock.calls[0]
    expect(path).toBe('/api/projetos/importar')
    expect(form).toBeInstanceOf(FormData)
    expect(resolveFileForm(form)).toEqual({ arquivo: upload, nome: 'Importação', cliente: 'Cliente Alfa', cliente_usuario_id: '31' })
    expect([...form.keys()]).toEqual(['arquivo', 'nome', 'cliente', 'cliente_usuario_id'])
    expect(harness.navigate).not.toHaveBeenCalled()
    complete({ id: 52 })
    await Promise.resolve()
    await Promise.resolve()
    expect(harness.navigate).toHaveBeenCalledWith('/projetos/52/dados')
  })

  it('aceita arquivo por drop real e seleciona picker também pelo teclado', () => {
    click(button(render(), 'Novo projeto'))
    const initial = render()
    const dropZone = byLabel(initial, 'Arraste uma planilha aqui ou clique para selecionar um arquivo .xlsx')
    const dropped = file('drop.xlsx')
    const preventDefault = vi.fn()
    dropZone.props.onDrop({ preventDefault, dataTransfer: { files: [dropped] } })
    expect(preventDefault).toHaveBeenCalled()
    expect(text(byLabel(render(), 'Arraste uma planilha aqui ou clique para selecionar um arquivo .xlsx'))).toContain('drop.xlsx')

    // Enter and Space both activate the native input's click handler.
    const refreshedDrop = byLabel(render(), 'Arraste uma planilha aqui ou clique para selecionar um arquivo .xlsx')
    const input = byLabel(render(), 'Selecionar planilha .xlsx')
    const inputClick = (input.props.ref as { current: { click: ReturnType<typeof vi.fn> } }).current.click
    refreshedDrop.props.onKeyDown({ key: 'Enter', preventDefault })
    refreshedDrop.props.onKeyDown({ key: ' ', preventDefault })
    expect(preventDefault).toHaveBeenCalledTimes(3)
    expect(inputClick).toHaveBeenCalledTimes(2)
  })

  it('permite remover e substituir arquivo selecionado', () => {
    click(button(render(), 'Novo projeto'))
    choose(render(), file('primeiro.xlsx'))
    expect(text(byLabel(render(), 'Arraste uma planilha aqui ou clique para selecionar um arquivo .xlsx'))).toContain('primeiro.xlsx')
    click(button(render(), 'Substituir arquivo'))
    const input = byLabel(render(), 'Selecionar planilha .xlsx')
    choose(render(), file('segundo.xlsx'))
    expect(text(byLabel(render(), 'Arraste uma planilha aqui ou clique para selecionar um arquivo .xlsx'))).toContain('segundo.xlsx')
    click(button(render(), 'Remover arquivo'))
    expect(text(byLabel(render(), 'Arraste uma planilha aqui ou clique para selecionar um arquivo .xlsx'))).not.toContain('segundo.xlsx')
    expect(input).toBeDefined()
  })

  it('não permite que uma seleção inválida caia silenciosamente na criação vazia; erro limpa ao corrigir/remover', () => {
    click(button(render(), 'Novo projeto'))
    byLabel(render(), 'Nome do projeto').props.onChange({ target: { value: 'Projeto' } })
    choose(render(), file('incorreto.csv'))
    expect(find(render(), (element) => element.props.role === 'alert').props.children).toBe('Selecione uma planilha .xlsx no template padrão.')
    click(button(render(), 'Salvar'))
    expect(harness.post).not.toHaveBeenCalled()
    expect(harness.postForm).not.toHaveBeenCalled()

    choose(render(), file('corrigido.xlsx'))
    expect(render().some((element) => element.props.role === 'alert')).toBe(false)
    click(button(render(), 'Remover arquivo'))
    expect(render().some((element) => element.props.role === 'alert')).toBe(false)
  })

  it.each([
    ['extensão inválida', file('dados.csv'), 'Selecione uma planilha .xlsx no template padrão.'],
    ['arquivo vazio', file('vazio.xlsx', 0), 'O arquivo selecionado está vazio.'],
    ['arquivo acima de 10 MiB', file('grande.xlsx', 10 * 1024 * 1024 + 1), 'O arquivo deve ter até 10 MB.'],
  ])('rejeita %s com erro visível e bloqueia submissão inválida', (_case, candidate, error) => {
    click(button(render(), 'Novo projeto'))
    byLabel(render(), 'Nome do projeto').props.onChange({ target: { value: 'Projeto' } })
    choose(render(), candidate as File)
    if (error) expect(find(render(), (element) => element.props.role === 'alert').props.children).toBe(error)
    click(button(render(), 'Salvar'))
    expect(harness.postForm).not.toHaveBeenCalled()
    expect(harness.post).not.toHaveBeenCalled()
  })

  it('impede submissões repetidas enquanto a requisição está pendente e bloqueia seleção, remoção e cancelamento', () => {
    let complete!: (value: { id: number }) => void
    harness.postForm.mockReturnValue(new Promise((resolve) => { complete = resolve }))
    click(button(render(), 'Novo projeto'))
    let modal = render()
    byLabel(modal, 'Nome do projeto').props.onChange({ target: { value: 'Projeto' } })
    choose(modal, file('um.xlsx'))
    modal = render()
    const save = button(modal, 'Salvar')
    click(save)
    click(save)
    expect(harness.postForm).toHaveBeenCalledTimes(1)
    modal = render()
    expect(button(modal, 'Salvando').props.disabled).toBe(true)
    expect(button(modal, 'Cancelar').props.disabled).toBe(true)
    expect(byLabel(modal, 'Selecionar planilha .xlsx').props.disabled).toBe(true)
    expect(button(modal, 'Remover arquivo').props.disabled).toBe(true)
    const preventDefault = vi.fn()
    byLabel(modal, 'Arraste uma planilha aqui ou clique para selecionar um arquivo .xlsx').props.onDrop({ preventDefault, dataTransfer: { files: [file('dois.xlsx')] } })
    expect(text(byLabel(render(), 'Arraste uma planilha aqui ou clique para selecionar um arquivo .xlsx'))).toContain('um.xlsx')
    complete({ id: 80 })
  })

  it('mantém modal, metadados e arquivo em falha do servidor sem navegar', async () => {
    harness.postForm.mockRejectedValue(new Error('Falha do servidor'))
    click(button(render(), 'Novo projeto'))
    let modal = render()
    byLabel(modal, 'Nome do projeto').props.onChange({ target: { value: 'Projeto que fica' } })
    byLabel(modal, 'Cliente (opcional)').props.onChange({ target: { value: 'Cliente persistente' } })
    choose(modal, file('mantido.xlsx'))
    click(button(render(), 'Salvar'))
    await Promise.resolve()
    await Promise.resolve()
    modal = render()
    expect(byLabel(modal, 'Nome do projeto').props.value).toBe('Projeto que fica')
    expect(byLabel(modal, 'Cliente (opcional)').props.value).toBe('Cliente persistente')
    expect(text(byLabel(modal, 'Arraste uma planilha aqui ou clique para selecionar um arquivo .xlsx'))).toContain('mantido.xlsx')
    expect(find(modal, (element) => element.props.role === 'alert').props.children).toBe('Falha do servidor')
    expect(harness.navigate).not.toHaveBeenCalled()
  })

  it('remove a área opcional da tela inicial e do modal de edição; reabrir criação reinicia seleção', () => {
    expect(render().some((element) => element.props['aria-label'] === 'Arraste uma planilha aqui ou clique para selecionar um arquivo .xlsx')).toBe(false)
    click(button(render(), 'Novo projeto'))
    choose(render(), file('temporario.xlsx'))
    click(button(render(), 'Cancelar'))

    // Modal closed; editing an existing project never exposes the create-only import area.
    harness.states[0] = [{ id: 9, nome: 'Existente', cliente: null, cliente_usuario_id: null, criado_em: '2026-01-01', num_locais: 1, num_itens: 1, totais: { investimento: 0, saldo_mensal: 0 } }]
    harness.states[3] = false
    const cardPage = render()
    click(byLabel(cardPage, 'Editar projeto Existente'))
    const editModal = render()
    expect(editModal.some((element) => element.props['aria-label'] === 'Arraste uma planilha aqui ou clique para selecionar um arquivo .xlsx')).toBe(false)
    click(button(editModal, 'Cancelar'))
    click(button(render(), 'Novo projeto'))
    expect(text(byLabel(render(), 'Arraste uma planilha aqui ou clique para selecionar um arquivo .xlsx'))).not.toContain('temporario.xlsx')
  })
})

import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtData, fmtMoeda } from '../lib/format'
import { validarArquivoPlanilha } from '../lib/import-file'
import type { ProjetoResumo } from '../lib/types'
import { construirRotaProjeto, ROTAS_CANONICAS } from '../lib/routes'
import { ProjetosCarregando } from '../components/ProjetoLoading'
import AppShell from '../components/AppShell'
import Botao from '../components/ui/Botao'
import Modal from '../components/ui/Modal'
import KpiCard from '../components/KpiCard'

const ICONE_ABRIR = (
  <svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
    <polyline points="15 3 21 3 21 9" />
    <line x1="10" y1="14" x2="21" y2="3" />
  </svg>
)
const ICONE_PLANILHA = (
  <svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="3" y="3" width="18" height="18" rx="2" />
    <line x1="3" y1="9" x2="21" y2="9" />
    <line x1="3" y1="15" x2="21" y2="15" />
    <line x1="9" y1="3" x2="9" y2="21" />
  </svg>
)
const ICONE_EDITAR = (
  <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" />
    <path d="M18.5 2.5a2.1 2.1 0 0 1 3 3L12 15l-4 1 1-4z" />
  </svg>
)
const ICONE_LIXO = (
  <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="3 6 5 6 21 6" />
    <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
  </svg>
)

interface UsuarioOption {
  id: number
  nome: string
  username: string
}

function ModalProjeto({
  titulo,
  valorNome,
  valorCliente,
  valorClienteUsuario,
  onNome,
  onCliente,
  onClienteUsuario,
  clientes,
  aoSalvar,
  aoCancelar,
  salvando,
  planilha,
  aoSelecionarPlanilha,
  erroModal,
  erroNome,
  bloqueado,
}: {
  titulo: string
  valorNome: string
  valorCliente: string
  valorClienteUsuario: number | null
  onNome: (v: string) => void
  onCliente: (v: string) => void
  onClienteUsuario: (id: number | null) => void
  clientes: UsuarioOption[]
  aoSalvar: () => void
  aoCancelar: () => void
  salvando: boolean
  planilha?: File | null
  aoSelecionarPlanilha?: (file: File | undefined) => void
  erroModal?: string
  erroNome?: string
  bloqueado?: boolean
}) {
  const [arrastando, setArrastando] = useState(false)
  const inputPlanilhaRef = useRef<HTMLInputElement>(null)
  return (
    <Modal titulo={titulo} onFechar={() => { if (!bloqueado) aoCancelar() }}>
      <div className="max-h-[calc(100dvh-8rem)] overflow-y-auto pr-1">
      <label className="block text-[12px] mb-1.5" style={{ color: 'var(--cor-mutado)' }}>Nome do projeto</label>
      <input
        autoFocus
        value={valorNome}
        onChange={(e) => onNome(e.target.value)}
        aria-label="Nome do projeto"
        disabled={bloqueado}
        onKeyDown={(e) => e.key === 'Enter' && void aoSalvar()}
        placeholder="Ex.: Cliente X — Filiais 2026"
        className="w-full rounded-lg px-3 py-2 text-sm border outline-none mb-3"
        style={{
          borderColor: 'var(--cor-borda)',
          background: 'var(--cor-elevado)',
          color: 'var(--cor-tinta)',
        }}
      />
      <label className="block text-[12px] mb-1.5" style={{ color: 'var(--cor-mutado)' }}>Cliente (opcional)</label>
      <input
        value={valorCliente}
        onChange={(e) => onCliente(e.target.value)}
        aria-label="Cliente (opcional)"
        disabled={bloqueado}
        onKeyDown={(e) => e.key === 'Enter' && void aoSalvar()}
        placeholder="Nome do cliente"
        className="w-full rounded-lg px-3 py-2 text-sm border outline-none mb-3"
        style={{
          borderColor: 'var(--cor-borda)',
          background: 'var(--cor-elevado)',
          color: 'var(--cor-tinta)',
        }}
      />
      <label className="block text-[12px] mb-1.5" style={{ color: 'var(--cor-mutado)' }}>
        Acesso do cliente (opcional)
      </label>
      <select
        value={valorClienteUsuario == null ? '' : String(valorClienteUsuario)}
        onChange={(e) => onClienteUsuario(e.target.value ? Number(e.target.value) : null)}
        aria-label="Acesso do cliente (opcional)"
        disabled={bloqueado}
        className="w-full rounded-lg px-3 py-2 text-sm border outline-none"
        style={{
          borderColor: 'var(--cor-borda)',
          background: 'var(--cor-elevado)',
          color: 'var(--cor-tinta)',
        }}
      >
        <option value="">Sem acesso de cliente</option>
        {clientes.map((c) => (
          <option key={c.id} value={c.id}>{c.nome} ({c.username})</option>
        ))}
      </select>
      {aoSelecionarPlanilha && <section className="mt-4" aria-label="Planilha inicial opcional">
        <div className="text-[12px] font-medium mb-1.5" style={{ color: 'var(--cor-mutado)' }}>Planilha inicial (opcional)</div>
        <input ref={inputPlanilhaRef} type="file" accept=".xlsx" className="hidden" disabled={bloqueado} aria-label="Selecionar planilha .xlsx" onChange={(e) => { aoSelecionarPlanilha(e.target.files?.[0]); e.currentTarget.value = '' }} />
        <div role="button" aria-disabled={bloqueado} aria-busy={bloqueado} tabIndex={bloqueado ? -1 : 0} aria-label="Arraste uma planilha aqui ou clique para selecionar um arquivo .xlsx" onClick={() => !bloqueado && inputPlanilhaRef.current?.click()} onKeyDown={(e) => { if (!bloqueado && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); inputPlanilhaRef.current?.click() } }} onDragOver={(e) => { e.preventDefault(); if (!bloqueado) setArrastando(true) }} onDragLeave={() => setArrastando(false)} onDrop={(e) => { e.preventDefault(); setArrastando(false); if (!bloqueado) aoSelecionarPlanilha(e.dataTransfer.files[0]) }} className="rounded-xl border border-dashed px-4 py-4 text-center transition-colors focus:outline-none focus:ring-2 focus:ring-[#18d6ec]" style={{ borderColor: arrastando ? '#18d6ec' : 'var(--cor-borda)', background: arrastando ? 'rgba(24,214,236,.08)' : 'rgba(255,255,255,.015)', cursor: bloqueado ? 'not-allowed' : 'pointer' }}>
          {planilha ? <><div className="text-sm font-medium truncate" style={{ color: 'var(--cor-tinta)' }}>{planilha.name}</div><div className="mt-1 text-xs" style={{ color: 'var(--cor-mutado)' }}>Planilha selecionada</div></> : <><div className="text-[13px] font-medium" style={{ color: 'var(--cor-tinta)' }}>Arraste uma planilha aqui</div><div className="mt-0.5 text-[12px]" style={{ color: 'var(--cor-mutado)' }}>ou clique para selecionar um arquivo .xlsx</div></>}
        </div>
        {planilha && <div className="flex items-center gap-3 mt-2"><button type="button" disabled={bloqueado} onClick={() => inputPlanilhaRef.current?.click()} className="text-xs underline" style={{ color: 'var(--cor-mutado)' }}>Substituir arquivo</button><button type="button" disabled={bloqueado} onClick={() => aoSelecionarPlanilha(undefined)} className="text-xs underline" style={{ color: 'var(--cor-alerta)' }}>Remover arquivo</button></div>}
        {erroModal && <div role="alert" className="mt-2 text-xs" style={{ color: 'var(--cor-alerta)' }}>{erroModal}</div>}
        {erroNome && <div role="alert" className="mt-2 text-xs" style={{ color: 'var(--cor-alerta)' }}>{erroNome}</div>}
      </section>}
      <div className="flex justify-end gap-2 mt-5">
        <Botao variante="fantasma" onClick={aoCancelar} disabled={bloqueado}>Cancelar</Botao>
        <Botao onClick={() => void aoSalvar()} disabled={salvando || bloqueado}>{salvando ? 'Salvando…' : 'Salvar'}</Botao>
      </div>
      </div>
    </Modal>
  )
}

export default function ProjetosPage() {
  const navigate = useNavigate()
  const { usuario } = useAuth()
  const papel = usuario?.papel ?? 'usuario'
  const somenteLeitura = papel === 'cliente'
  const [projetos, setProjetos] = useState<ProjetoResumo[]>([])
  const [clientes, setClientes] = useState<UsuarioOption[]>([])
  const [erro, setErro] = useState('')
  const [carregando, setCarregando] = useState(true)
  const [modalNovo, setModalNovo] = useState(false)
  const [modalEditar, setModalEditar] = useState<ProjetoResumo | null>(null)
  const [modalExcluir, setModalExcluir] = useState<ProjetoResumo | null>(null)
  const [nomeCampo, setNomeCampo] = useState('')
  const [clienteCampo, setClienteCampo] = useState('')
  const [clienteUsuarioCampo, setClienteUsuarioCampo] = useState<number | null>(null)
  const [salvando, setSalvando] = useState(false)
  const [planilhaInicial, setPlanilhaInicial] = useState<File | null>(null)
  const [erroNovo, setErroNovo] = useState('')
  const [erroArquivo, setErroArquivo] = useState('')
  const [erroNome, setErroNome] = useState('')
  const salvandoRef = useRef(false)
  const [busca, setBusca] = useState('')

  function rotaDados(projetoId: number) {
    return construirRotaProjeto(ROTAS_CANONICAS.projetoDados, projetoId) ?? ROTAS_CANONICAS.projetos
  }

  async function carregar() {
    setCarregando(true)
    try {
      setProjetos(await api.get<ProjetoResumo[]>('/api/projetos'))
      setErro('')
    } catch (e) {
      setErro(e instanceof Error ? e.message : 'Erro ao carregar projetos.')
    } finally {
      setCarregando(false)
    }
  }

  async function carregarClientes() {
    if (somenteLeitura) return
    try {
      const usuarios = await api.get<Array<{ id: number; nome: string; username: string; papel: string }>>('/api/users')
      setClientes(usuarios.filter((u) => u.papel === 'cliente').map((u) => ({ id: u.id, nome: u.nome, username: u.username })))
    } catch {
      setClientes([])
    }
  }

  useEffect(() => {
    void carregar()
    void carregarClientes()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  function abrirNovo() {
    setNomeCampo('')
    setClienteCampo('')
    setClienteUsuarioCampo(null)
    setPlanilhaInicial(null)
    setErroNovo('')
    salvandoRef.current = false
    setSalvando(false)
    setErroArquivo('')
    setErroNome('')
    setErroNovo('')
    setModalNovo(true)
  }

  function abrirEditar(projeto: ProjetoResumo) {
    setModalEditar(projeto)
    setNomeCampo(projeto.nome)
    setClienteCampo(projeto.cliente ?? '')
    setClienteUsuarioCampo(projeto.cliente_usuario_id ?? null)
  }

  async function salvarNovo() {
    if (salvandoRef.current) return
    if (erroArquivo) return
    if (!nomeCampo.trim()) { setErroNome('Informe o nome do projeto.'); return }
    salvandoRef.current = true
    setSalvando(true)
    setErroNovo('')
    setErroNome('')
    try {
      const criado = planilhaInicial
        ? await (() => { const form = new FormData(); form.append('arquivo', planilhaInicial); form.append('nome', nomeCampo.trim()); if (clienteCampo.trim()) form.append('cliente', clienteCampo.trim()); if (clienteUsuarioCampo != null) form.append('cliente_usuario_id', String(clienteUsuarioCampo)); return api.postForm<{ id: number }>('/api/projetos/importar', form) })()
        : await api.post<{ id: number }>('/api/projetos', { nome: nomeCampo.trim(), cliente: clienteCampo.trim() || undefined, cliente_usuario_id: clienteUsuarioCampo })
      setModalNovo(false)
      navigate(rotaDados(criado.id))
    } catch (e) {
      setErroNovo(e instanceof Error ? e.message : 'Erro ao criar projeto.')
      salvandoRef.current = false
      setSalvando(false)
    }
  }

  async function salvarEditar() {
    if (!modalEditar || !nomeCampo.trim()) return
    setSalvando(true)
    try {
      await api.patch(`/api/projetos/${modalEditar.id}`, {
        nome: nomeCampo.trim(),
        cliente: clienteCampo.trim() || null,
        cliente_usuario_id: clienteUsuarioCampo,
      })
      setModalEditar(null)
      await carregar()
    } catch (e) {
      setErro(e instanceof Error ? e.message : 'Erro ao renomear projeto.')
    } finally {
      setSalvando(false)
    }
  }

  async function excluir() {
    if (!modalExcluir) return
    setSalvando(true)
    try {
      await api.delete(`/api/projetos/${modalExcluir.id}`)
      setModalExcluir(null)
      await carregar()
    } catch (e) {
      setErro(e instanceof Error ? e.message : 'Erro ao excluir projeto.')
    } finally {
      setSalvando(false)
    }
  }

  function selecionarArquivo(file: File | undefined) {
    if (!file) { setPlanilhaInicial(null); setErroArquivo(''); setErroNovo(''); return }
    if (!validarArquivoPlanilha(file) || file.size === 0 || file.size > 10 * 1024 * 1024) {
      setPlanilhaInicial(null)
      setErroArquivo(!validarArquivoPlanilha(file) ? 'Selecione uma planilha .xlsx no template padrão.' : file.size === 0 ? 'O arquivo selecionado está vazio.' : 'O arquivo deve ter até 10 MB.')
      return
    }
    setErroArquivo('')
    setErroNovo('')
    setPlanilhaInicial(file)
  }

  const totais = useMemo(() => {
    const numLocais = projetos.reduce((soma, p) => soma + p.num_locais, 0)
    const numItens = projetos.reduce((soma, p) => soma + p.num_itens, 0)
    const investimento = projetos.reduce((soma, p) => soma + p.totais.investimento, 0)
    const saldo = projetos.reduce((soma, p) => soma + p.totais.saldo_mensal, 0)
    return { numLocais, numItens, investimento, saldo }
  }, [projetos])

  const filtrados = useMemo(() => {
    const termo = busca.trim().toLowerCase()
    if (!termo) return projetos
    return projetos.filter(
      (p) => p.nome.toLowerCase().includes(termo) || (p.cliente ?? '').toLowerCase().includes(termo)
    )
  }, [projetos, busca])

  return (
    <AppShell saudacao busca buscaValor={busca} onBusca={setBusca} buscaPlaceholder="Buscar projetos ou clientes…"
      acoes={
        !somenteLeitura ? (
          <>
            <Botao onClick={abrirNovo}>
              <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></svg>
              Novo projeto
            </Botao>
          </>
        ) : undefined
      }
    >
      {!carregando && projetos.length > 0 && (
        <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 mb-8">
          <KpiCard rotulo="Projetos" valor={String(projetos.length)} sub="Total cadastrados" cor="#5b8cff" />
          <KpiCard rotulo="Locais" valor={String(totais.numLocais)} sub="Unidades analisadas" cor="#18d6ec" atraso={60} />
          <KpiCard rotulo="Investimento" valor={fmtMoeda(totais.investimento)} sub="Mão de obra + equipamento" cor="#e07b1a" atraso={120} />
          <KpiCard rotulo="Saldo mensal" valor={fmtMoeda(totais.saldo)} sub="Somado dos locais" cor="#10b981" atraso={180} />
        </div>
      )}

      {erro && <div className="text-sm mb-4" style={{ color: 'var(--cor-alerta)' }}>{erro}</div>}

      {carregando && <ProjetosCarregando />}

      {!carregando && filtrados.length === 0 && (
        <div className="rounded-2xl border p-10 text-center" style={{ background: 'var(--cor-superficie)', borderColor: 'var(--cor-borda)' }}>
          <div className="text-[15px] font-semibold mb-1.5" style={{ color: 'var(--cor-tinta)' }}>
            {busca ? 'Nenhum projeto encontrado' : 'Nenhum projeto cadastrado'}
          </div>
          <div className="text-[13px] leading-relaxed mb-4" style={{ color: 'var(--cor-mutado)' }}>
            {busca
              ? `Nada corresponde a “${busca}”.`
              : 'Crie um projeto e preencha os dados na tela, ou importe uma planilha no template padrão para começar.'}
          </div>
          {busca ? <Botao variante="secundario" onClick={() => setBusca('')}>Limpar busca</Botao> : !somenteLeitura && (
            <Botao onClick={abrirNovo}>
              <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></svg>
              Criar primeiro projeto
            </Botao>
          )}
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {filtrados.map((projeto) => (
          <div
            key={projeto.id}
            className="group rounded-2xl border border-[#1e2746]/80 bg-[#0c111c]/90 p-1 shadow-[0_8px_24px_rgba(0,0,0,0.3)] hover:border-[#2e59f6]/60 hover:shadow-[0_12px_32px_rgba(46,89,246,0.18)] transition-all duration-200"
          >
            <div className="rounded-[calc(1rem-2px)] p-4 border border-[#1f2740]/40 bg-[#121622]/90 flex flex-col gap-4 shadow-[inset_0_1px_1px_rgba(255,255,255,0.05)]">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <button
                    type="button"
                    onClick={() => navigate(construirRotaProjeto(ROTAS_CANONICAS.projetoVisaoGeral, projeto.id) ?? ROTAS_CANONICAS.projetos)}
                    className="text-[15px] font-semibold text-left leading-snug transition-colors text-[#f5f7fc] group-hover:text-[#18d6ec]"
                  >
                    {projeto.nome}
                  </button>
                  <div className="text-[12px] mt-1 truncate text-[#8fa3c7]">
                    {projeto.cliente ?? 'Sem cliente'} · {fmtData(projeto.criado_em)}
                  </div>
                </div>
                <span className={`shrink-0 rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
                  projeto.num_locais === 0 && projeto.num_itens === 0
                    ? 'border-[#e07b1a]/40 bg-[#e07b1a]/10 text-[#e07b1a]'
                    : 'border-[#10b981]/40 bg-[#10b981]/10 text-[#10b981]'
                }`}>
                  {projeto.num_locais === 0 && projeto.num_itens === 0 ? 'Sem dados' : 'Cadastrado'}
                </span>
              </div>

              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="rounded-xl px-2 py-2 border border-[#1f2740]/60 bg-[#172036]/60">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[#8fa3c7]">Locais</div>
                  <div className="text-[14px] font-bold tabular-nums text-[#f5f7fc]">{projeto.num_locais}</div>
                </div>
                <div className="rounded-xl px-2 py-2 border border-[#1f2740]/60 bg-[#172036]/60">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[#8fa3c7]">Itens</div>
                  <div className="text-[14px] font-bold tabular-nums text-[#f5f7fc]">{projeto.num_itens}</div>
                </div>
                <div className="rounded-xl px-2 py-2 border border-[#1f2740]/60 bg-[#172036]/60">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[#8fa3c7]">Invest.</div>
                  <div className="text-[14px] font-bold tabular-nums text-[#f5f7fc]">{fmtMoeda(projeto.totais.investimento)}</div>
                </div>
              </div>

              <div className="flex items-center justify-between gap-1.5 pt-2 border-t border-[#1f2740]/80">
                <button
                  type="button"
                  onClick={() => navigate(construirRotaProjeto(ROTAS_CANONICAS.projetoVisaoGeral, projeto.id) ?? ROTAS_CANONICAS.projetos)}
                  aria-label={`Abrir visão geral do projeto ${projeto.nome}`}
                  className="h-8 rounded-xl bg-gradient-to-r from-[#2e59f6] to-[#1f4fe6] px-3 text-xs font-semibold text-white inline-flex items-center gap-1.5 shadow-[0_2px_8px_rgba(46,89,246,0.3)] hover:brightness-110 active:scale-95 transition-all"
                >
                  {ICONE_ABRIR}
                  Abrir visão geral
                </button>
              <button
                onClick={() => navigate(rotaDados(projeto.id))}
                className="h-8 px-2.5 rounded-lg text-[12.5px] font-medium inline-flex items-center gap-1.5 transition-colors"
                style={{ color: 'var(--cor-mutado)' }}
              >
                {ICONE_PLANILHA}
                Planilha
              </button>
              {!somenteLeitura && (
                <>
                  <button
                    type="button"
                    onClick={() => abrirEditar(projeto)}
                    title="Renomear"
                    aria-label={`Editar projeto ${projeto.nome}`}
                    className="h-8 w-8 rounded-lg inline-flex items-center justify-center transition-colors"
                    style={{ color: 'var(--cor-mutado)' }}
                  >
                    {ICONE_EDITAR}
                  </button>
                  <button
                    type="button"
                    onClick={() => setModalExcluir(projeto)}
                    title="Excluir"
                    aria-label={`Excluir projeto ${projeto.nome}`}
                    className="h-8 w-8 rounded-lg inline-flex items-center justify-center transition-colors"
                    style={{ color: 'var(--cor-mutado)' }}
                  >
                    {ICONE_LIXO}
                  </button>
                </>
              )}
            </div>
          </div>
        </div>
        ))}
      </div>

      {modalNovo && (
        <ModalProjeto
          titulo="Novo projeto"
          valorNome={nomeCampo}
          valorCliente={clienteCampo}
          valorClienteUsuario={clienteUsuarioCampo}
          onNome={(v) => { setNomeCampo(v); setErroNome('') }}
          onCliente={setClienteCampo}
          onClienteUsuario={setClienteUsuarioCampo}
          clientes={clientes}
          aoSalvar={salvarNovo}
          aoCancelar={() => { if (!salvando) setModalNovo(false) }}
          salvando={salvando}
          planilha={planilhaInicial}
          aoSelecionarPlanilha={selecionarArquivo}
          erroModal={erroArquivo || erroNovo}
          erroNome={erroNome}
          bloqueado={salvando}
        />
      )}

      {modalEditar && (
        <ModalProjeto
          titulo="Editar projeto"
          valorNome={nomeCampo}
          valorCliente={clienteCampo}
          valorClienteUsuario={clienteUsuarioCampo}
          onNome={setNomeCampo}
          onCliente={setClienteCampo}
          onClienteUsuario={setClienteUsuarioCampo}
          clientes={clientes}
          aoSalvar={salvarEditar}
          aoCancelar={() => setModalEditar(null)}
          salvando={salvando}
        />
      )}

      {modalExcluir && (
        <Modal titulo="Excluir projeto?" onFechar={() => setModalExcluir(null)}>
          <p className="text-[13px] leading-relaxed" style={{ color: 'var(--cor-mutado)' }}>
            O projeto <b style={{ color: 'var(--cor-tinta)' }}>{modalExcluir.nome}</b> e todos os seus locais e
            itens serão removidos. Essa ação não pode ser desfeita.
          </p>
          <div className="flex justify-end gap-2 mt-5">
            <Botao variante="fantasma" onClick={() => setModalExcluir(null)}>Cancelar</Botao>
            <Botao variante="perigo" onClick={() => void excluir()} disabled={salvando}>Excluir</Botao>
          </div>
        </Modal>
      )}
    </AppShell>
  )
}

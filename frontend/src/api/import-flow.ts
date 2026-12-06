/** 检测导入回单工作流接口封装：统一走 /api，业务失败以 200 + ok:false 返回。 */
import { request } from './client'

export type FlowData = Record<string, any>

async function readJson<T>(response: Response): Promise<T> {
  const text = await response.text()
  if (!text) return {} as T
  try {
    return JSON.parse(text) as T
  } catch {
    return { _raw: text } as unknown as T
  }
}

export async function flowGet<T = FlowData>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) {
    const data = await readJson<FlowData>(response)
    throw new Error(data?.detail ?? `接口返回 ${response.status}，数据未更新`)
  }
  return readJson<T>(response)
}

export async function flowPost<T = FlowData>(path: string, body: unknown = {}): Promise<T> {
  const response = await request(path, {
    method: 'POST',
    body: JSON.stringify(body ?? {}),
  })
  const data = await readJson<T>(response)
  if (!response.ok) {
    throw new Error((data as FlowData)?.detail ?? `接口返回 ${response.status}，操作未完成`)
  }
  return data
}

export const flowApi = {
  stats: () => flowGet<FlowData>('/api/import-flow/stats'),
  listReceipts: (query: Record<string, string | number | undefined> = {}) => {
    const params = new URLSearchParams()
    Object.entries(query).forEach(([key, value]) => {
      if (value !== undefined && value !== '' && value !== null) params.set(key, String(value))
    })
    const qs = params.toString()
    return flowGet<{ items: FlowData[]; total: number }>(`/api/import-flow/receipts${qs ? `?${qs}` : ''}`)
  },
  getReceipt: (key: string | number) => flowGet<{ ok: boolean; receipt: FlowData }>(`/api/import-flow/receipts/${encodeURIComponent(String(key))}`),
  importReceipt: (payload: FlowData) => flowPost<FlowData>('/api/import-flow/receipts/import', payload),
  qcEnableRow: (key: string | number, body: FlowData) =>
    flowPost<FlowData>(`/api/import-flow/receipts/${encodeURIComponent(String(key))}/qc-enable-row`, body),
  handToBench: (key: string | number, body: FlowData = {}) =>
    flowPost<FlowData>(`/api/import-flow/receipts/${encodeURIComponent(String(key))}/hand-to-bench`, body),
  pendingSigning: () => flowGet<{ items: FlowData[]; total: number }>('/api/import-flow/pending-signing'),
  submitSigning: (body: FlowData) => flowPost<FlowData>('/api/import-flow/signings', body),
  listSignings: (detectionNo?: string) =>
    flowGet<{ items: FlowData[]; total: number }>(`/api/import-flow/signings${detectionNo ? `?检测编号=${encodeURIComponent(detectionNo)}` : ''}`),
  listTubes: (query: Record<string, string | undefined> = {}) => {
    const params = new URLSearchParams()
    Object.entries(query).forEach(([key, value]) => {
      if (value) params.set(key, value)
    })
    const qs = params.toString()
    return flowGet<{ items: FlowData[]; total: number }>(`/api/import-flow/tubes${qs ? `?${qs}` : ''}`)
  },
  takeTube: (tubeNo: string, body: FlowData = {}) =>
    flowPost<FlowData>(`/api/import-flow/tubes/${encodeURIComponent(tubeNo)}/take`, body),
  consumeTube: (tubeNo: string, body: FlowData) =>
    flowPost<FlowData>(`/api/import-flow/tubes/${encodeURIComponent(tubeNo)}/consume`, body),
  returnTube: (tubeNo: string, body: FlowData = {}) =>
    flowPost<FlowData>(`/api/import-flow/tubes/${encodeURIComponent(tubeNo)}/return`, body),
  listConsumptions: (detectionNo?: string) =>
    flowGet<{ items: FlowData[]; total: number }>(`/api/import-flow/consumptions${detectionNo ? `?检测编号=${encodeURIComponent(detectionNo)}` : ''}`),
  createBenchConfirmation: (body: FlowData) =>
    flowPost<FlowData>('/api/import-flow/bench-confirmations', body),
  listQc: (detectionNo?: string) =>
    flowGet<{ items: FlowData[]; total: number }>(`/api/import-flow/qc-rechecks${detectionNo ? `?检测编号=${encodeURIComponent(detectionNo)}` : ''}`),
  createQc: (body: FlowData) => flowPost<FlowData>('/api/import-flow/qc-rechecks', body),
  verifyQcMethod: (id: string | number, body: FlowData = {}) =>
    flowPost<FlowData>(`/api/import-flow/qc-rechecks/${id}/verify-method`, body),
  approveQc: (id: string | number, body: FlowData = {}) =>
    flowPost<FlowData>(`/api/import-flow/qc-rechecks/${id}/approve`, body),
  rejectQc: (id: string | number, body: FlowData = {}) =>
    flowPost<FlowData>(`/api/import-flow/qc-rechecks/${id}/reject`, body),
  listRevisions: (detectionNo?: string) =>
    flowGet<{ items: FlowData[]; total: number }>(`/api/import-flow/revisions${detectionNo ? `?检测编号=${encodeURIComponent(detectionNo)}` : ''}`),
  trace: (detectionNo: string) =>
    flowGet<FlowData>(`/api/import-flow/cases/${encodeURIComponent(detectionNo)}/trace`),
}

import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import SoilPollutionDashboard from '@/views/SoilPollutionDashboard.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import ImportReceiptView from '@/views/ImportReceiptView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/dashboard', name: 'dashboard', component: SoilPollutionDashboard },
    { path: '/import-receipt', name: 'import-receipt', component: ImportReceiptView },
    { path: '/qc-recheck', redirect: { path: '/import-receipt', query: { tab: 'recheck' } } },
    { path: '/trace', redirect: { path: '/import-receipt', query: { tab: 'trace' } } },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router

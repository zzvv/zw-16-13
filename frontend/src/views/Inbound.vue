<template>
  <div>
    <el-row justify="space-between" class="mb-4">
      <el-select v-model="filter.status" placeholder="状态" clearable style="width: 140px" @change="load">
        <el-option label="待入库" value="pending" />
        <el-option label="已完成" value="completed" />
      </el-select>
      <el-button type="primary" @click="dialogVisible = true" :icon="Plus">新建入库单</el-button>
    </el-row>

    <el-table :data="orders" border v-loading="loading">
      <el-table-column prop="order_no" label="单号" width="160" />
      <el-table-column prop="order_type" label="类型" width="100">
        <template #default="{ row }">{{ typeLabel(row.order_type) }}</template>
      </el-table-column>
      <el-table-column prop="supplier" label="供应商" />
      <el-table-column prop="total_qty" label="数量" width="80" />
      <el-table-column prop="status" label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="row.status === 'completed' ? 'success' : 'warning'">{{ row.status === 'completed' ? '已完成' : '待入库' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="120">
        <template #default="{ row }">
          <el-button v-if="row.status === 'pending'" type="primary" size="small" @click="openReceive(row)">收货</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" title="新建入库单" width="600px">
      <el-form :model="form" label-width="80px">
        <el-form-item label="类型">
          <el-select v-model="form.order_type" style="width: 100%">
            <el-option label="采购入库" value="purchase" />
            <el-option label="退货入库" value="return" />
            <el-option label="调拨入库" value="transfer_in" />
          </el-select>
        </el-form-item>
        <el-form-item label="供应商"><el-input v-model="form.supplier" /></el-form-item>
        <el-form-item label="备注"><el-input v-model="form.remark" type="textarea" /></el-form-item>
        <el-form-item label="商品明细">
          <div v-for="(item, idx) in form.items" :key="idx" class="item-row">
            <el-select v-model="item.sku_id" placeholder="选择SKU" style="width: 180px">
              <el-option v-for="s in skuList" :key="s.id" :label="s.name" :value="s.id" />
            </el-select>
            <el-input-number v-model="item.expected_qty" :min="1" placeholder="数量" style="width: 120px" />
            <el-button type="danger" text @click="form.items.splice(idx, 1)">删除</el-button>
          </div>
          <el-button type="primary" text @click="form.items.push({ sku_id: '', expected_qty: 1 })">+ 添加商品</el-button>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submit">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="receiveDialog" title="入库收货" width="700px">
      <el-form v-if="currentOrder" label-width="100px">
        <div v-for="item in currentOrder.items" :key="item.id" class="receive-row">
          <div class="receive-item-header">
            <p class="item-name">{{ item.sku?.name }} - 预计: {{ item.expected_qty }}</p>
            <div v-if="receiveMap[item.id].location_id && locationCapacity[receiveMap[item.id].location_id]" class="capacity-info" :class="{ 'over-capacity': isLocationOverCapacity(item.id) }">
              容量: {{ locationCapacity[receiveMap[item.id].location_id]?.used_qty }}/{{ locationCapacity[receiveMap[item.id].location_id]?.capacity }}
              (剩余: {{ locationCapacity[receiveMap[item.id].location_id]?.available_capacity }})
              <span v-if="locationCapacity[receiveMap[item.id].location_id]?.force_used_qty > 0" class="force-tag">
                含强制占用 {{ locationCapacity[receiveMap[item.id].location_id]?.force_used_qty }}
              </span>
            </div>
          </div>
          <div class="receive-item-inputs">
            <el-input-number v-model="receiveMap[item.id].actual_qty" :min="0" placeholder="实收数量" @change="checkItemCapacity(item.id)" />
            <el-select v-model="receiveMap[item.id].location_id" placeholder="入库库位" style="width: 180px" @change="onLocationChange(item.id)">
              <el-option v-for="l in areaList" :key="l.id" :label="l.name" :value="l.id" />
            </el-select>
            <el-input v-model="receiveMap[item.id].batch_no" placeholder="批次号" style="width: 140px" />
          </div>
          <div v-if="capacityChecks[item.id]?.is_over_capacity" class="capacity-warning">
            <el-icon><Warning /></el-icon>
            <span>库位容量不足！入库后: {{ capacityChecks[item.id]?.after_qty }}/{{ capacityChecks[item.id]?.capacity }}，超出 {{ capacityChecks[item.id]?.exceed_qty }} 件</span>
          </div>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="receiveDialog = false">取消</el-button>
        <el-button type="danger" v-if="hasOverCapacity && userStore.isAdmin" @click="openForceReceiveDialog">强制入库</el-button>
        <el-button type="primary" @click="doReceive">确认收货</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="forceReceiveDialog" title="强制入库确认" width="450px">
      <el-alert title="强制入库将导致库位超容，请谨慎操作" type="warning" show-icon class="mb-4" />
      <el-form label-width="100px">
        <el-form-item label="强制原因" required>
          <el-input v-model="forceReason" type="textarea" placeholder="请填写强制入库原因" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="forceReceiveDialog = false">取消</el-button>
        <el-button type="danger" @click="doForceReceive" :disabled="!forceReason.trim()">确认强制入库</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, computed } from 'vue'
import { Plus, Warning } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import request from '../api/request.js'
import { useUserStore } from '../stores/user.js'

const userStore = useUserStore()
const loading = ref(false)
const orders = ref([])
const skuList = ref([])
const areaList = ref([])
const filter = ref({ status: '' })
const dialogVisible = ref(false)
const receiveDialog = ref(false)
const forceReceiveDialog = ref(false)
const currentOrder = ref(null)
const receiveMap = ref({})
const locationCapacity = reactive({})
const capacityChecks = reactive({})
const forceReason = ref('')
const form = ref({ order_type: 'purchase', supplier: '', remark: '', items: [{ sku_id: '', expected_qty: 1 }] })

const hasOverCapacity = computed(() => {
  return Object.values(capacityChecks).some(c => c?.is_over_capacity)
})

function typeLabel(t) {
  const map = { purchase: '采购入库', return: '退货入库', transfer_in: '调拨入库', adjustment: '调整入库' }
  return map[t] || t
}

function isLocationOverCapacity(itemId) {
  return capacityChecks[itemId]?.is_over_capacity
}

async function loadLocationCapacity(locationId) {
  if (!locationId) return
  try {
    const data = await request.get(`/warehouse/areas/${locationId}/capacity`)
    locationCapacity[locationId] = data
  } catch (e) {
    console.error('Failed to load location capacity', e)
  }
}

async function checkItemCapacity(itemId) {
  const item = receiveMap.value[itemId]
  if (!item?.location_id || !item?.actual_qty) {
    capacityChecks[itemId] = null
    return
  }
  try {
    const allItems = Object.values(receiveMap.value).filter(r => r.location_id === item.location_id)
    const totalQty = allItems.reduce((sum, r) => sum + (r.actual_qty || 0), 0)
    const result = await request.post(`/warehouse/areas/${item.location_id}/check-capacity`, {
      incoming_qty: totalQty
    })
    for (const r of allItems) {
      const key = Object.keys(receiveMap.value).find(k => receiveMap.value[k] === r)
      if (key) {
        capacityChecks[key] = { ...result, incoming_qty: r.actual_qty, after_qty: result.current_qty + totalQty }
      }
    }
  } catch (e) {
    console.error('Capacity check failed', e)
  }
}

async function onLocationChange(itemId) {
  const locationId = receiveMap.value[itemId].location_id
  await loadLocationCapacity(locationId)
  await checkItemCapacity(itemId)
}

async function load() {
  loading.value = true
  const params = {}
  if (filter.value.status) params.status = filter.value.status
  orders.value = await request.get('/inbound', { params })
  loading.value = false
}

async function submit() {
  await request.post('/inbound', form.value)
  ElMessage.success('创建成功')
  dialogVisible.value = false
  form.value = { order_type: 'purchase', supplier: '', remark: '', items: [{ sku_id: '', expected_qty: 1 }] }
  load()
}

function openReceive(row) {
  currentOrder.value = row
  receiveMap.value = {}
  Object.keys(locationCapacity).forEach(k => delete locationCapacity[k])
  Object.keys(capacityChecks).forEach(k => delete capacityChecks[k])
  for (const item of row.items) {
    receiveMap.value[item.id] = { item_id: item.id, actual_qty: item.expected_qty, location_id: '', batch_no: '' }
  }
  receiveDialog.value = true
}

async function doReceive() {
  const items = Object.values(receiveMap.value)
  try {
    await request.post(`/inbound/${currentOrder.value.id}/receive`, items)
    ElMessage.success('收货完成')
    receiveDialog.value = false
    load()
  } catch (err) {
    const detail = err.response?.data?.detail
    if (detail?.capacity_checks) {
      detail.capacity_checks.forEach(check => {
        const itemKey = Object.keys(receiveMap.value).find(k => receiveMap.value[k].location_id === check.location_id)
        if (itemKey) {
          capacityChecks[itemKey] = check
        }
      })
      if (userStore.isAdmin) {
        ElMessageBox.confirm(
          '部分库位容量不足，是否强制入库？',
          '容量超限',
          {
            confirmButtonText: '强制入库',
            cancelButtonText: '取消',
            type: 'warning',
          }
        ).then(() => {
          openForceReceiveDialog()
        }).catch(() => {})
      }
    }
  }
}

function openForceReceiveDialog() {
  forceReason.value = ''
  forceReceiveDialog.value = true
}

async function doForceReceive() {
  if (!forceReason.value.trim()) {
    ElMessage.warning('请填写强制入库原因')
    return
  }
  const items = Object.values(receiveMap.value)
  try {
    await request.post(`/inbound/${currentOrder.value.id}/receive-force`, {
      items,
      force_reason: forceReason.value
    })
    ElMessage.success('强制入库完成')
    forceReceiveDialog.value = false
    receiveDialog.value = false
    load()
  } catch (e) {
    console.error('Force receive failed', e)
  }
}

onMounted(async () => {
  skuList.value = await request.get('/skus?limit=1000')
  areaList.value = await request.get('/warehouse/areas')
  load()
})
</script>

<style scoped>
.item-row { display: flex; gap: 8px; align-items: center; margin-bottom: 8px; }
.receive-row { border-bottom: 1px solid #eee; padding: 12px 0; }
.receive-item-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.receive-item-header p { margin: 0; font-size: 13px; font-weight: 500; }
.receive-item-inputs { display: flex; gap: 8px; align-items: center; }
.item-name { font-weight: 500; color: #303133; }
.capacity-info { font-size: 12px; color: #67c23a; }
.capacity-info.over-capacity { color: #f56c6c; }
.capacity-warning { display: flex; align-items: center; gap: 6px; margin-top: 8px; padding: 8px 12px; background: #fef0f0; border-radius: 4px; color: #f56c6c; font-size: 13px; }
.force-tag { margin-left: 6px; padding: 1px 6px; background: #fdf6ec; border: 1px solid #e6a23c; border-radius: 3px; color: #e6a23c; font-size: 11px; }
</style>

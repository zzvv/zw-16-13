<template>
  <div>
    <el-row :gutter="12" class="mb-4">
      <el-col :span="6">
        <el-input v-model="filter.batch_no" placeholder="批次号" clearable />
      </el-col>
      <el-col :span="6">
        <el-select v-model="filter.sku_id" placeholder="选择SKU" clearable style="width: 100%">
          <el-option v-for="s in skuList" :key="s.id" :label="s.name" :value="s.id" />
        </el-select>
      </el-col>
      <el-col :span="6">
        <el-select v-model="filter.location_id" placeholder="选择库位" clearable style="width: 100%">
          <el-option v-for="l in areaList" :key="l.id" :label="l.name" :value="l.id" />
        </el-select>
      </el-col>
      <el-col :span="6">
        <el-button type="primary" @click="load" :icon="Search">查询</el-button>
        <el-button @click="moveDialog = true" :icon="Sort">移库</el-button>
      </el-col>
    </el-row>

    <el-table :data="inventory" border v-loading="loading">
      <el-table-column prop="sku.name" label="商品" />
      <el-table-column prop="location.name" label="库位" />
      <el-table-column prop="batch_no" label="批次" />
      <el-table-column prop="quantity" label="数量" />
      <el-table-column prop="available_qty" label="可用" />
      <el-table-column prop="locked_qty" label="锁定" />
      <el-table-column prop="expiry_date" label="到期日">
        <template #default="{ row }">
          <span :style="{ color: isNearExpiry(row.expiry_date) ? '#f56c6c' : '' }">{{ formatDate(row.expiry_date) }}</span>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="moveDialog" title="库存移库" width="500px">
      <el-form :model="moveForm" label-width="100px">
        <el-form-item label="SKU">
          <el-select v-model="moveForm.sku_id" style="width: 100%" @change="checkMoveCapacity">
            <el-option v-for="s in skuList" :key="s.id" :label="s.name" :value="s.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="源库位">
          <el-select v-model="moveForm.from_location_id" style="width: 100%" @change="onFromLocationChange">
            <el-option v-for="l in areaList" :key="l.id" :label="l.name" :value="l.id" />
          </el-select>
        </el-form-item>
        <div v-if="fromLocationCapacity" class="capacity-info">
          源库位容量: {{ fromLocationCapacity.used_qty }}/{{ fromLocationCapacity.capacity }}
          (剩余: {{ fromLocationCapacity.available_capacity }})
          <span v-if="fromLocationCapacity.force_used_qty > 0" class="force-tag">
            含强制占用 {{ fromLocationCapacity.force_used_qty }}
          </span>
        </div>
        <el-form-item label="目标库位">
          <el-select v-model="moveForm.to_location_id" style="width: 100%" @change="onDestLocationChange">
            <el-option v-for="l in areaList" :key="l.id" :label="l.name" :value="l.id" />
          </el-select>
        </el-form-item>
        <div v-if="destLocationCapacity" class="capacity-info" :class="{ 'over-capacity': moveCapacityCheck?.is_over_capacity }">
          目标库位容量: {{ destLocationCapacity.used_qty }}/{{ destLocationCapacity.capacity }}
          (剩余: {{ destLocationCapacity.available_capacity }})
          <span v-if="destLocationCapacity.force_used_qty > 0" class="force-tag">
            含强制占用 {{ destLocationCapacity.force_used_qty }}
          </span>
        </div>
        <el-form-item label="批次号"><el-input v-model="moveForm.batch_no" @change="checkMoveCapacity" /></el-form-item>
        <el-form-item label="数量">
          <el-input-number v-model="moveForm.qty" :min="1" style="width: 100%" @change="checkMoveCapacity" />
        </el-form-item>
        <div v-if="moveCapacityCheck?.is_over_capacity" class="capacity-warning">
          <el-icon><Warning /></el-icon>
          <span>目标库位容量不足！移库后: {{ moveCapacityCheck.after_qty }}/{{ moveCapacityCheck.capacity }}，超出 {{ moveCapacityCheck.exceed_qty }} 件</span>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="moveDialog = false">取消</el-button>
        <el-button type="danger" v-if="moveCapacityCheck?.is_over_capacity && userStore.isAdmin" @click="openForceMoveDialog">强制移库</el-button>
        <el-button type="primary" @click="doMove">确定</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="forceMoveDialog" title="强制移库确认" width="450px">
      <el-alert title="强制移库将导致库位超容，请谨慎操作" type="warning" show-icon class="mb-4" />
      <el-form label-width="100px">
        <el-form-item label="强制原因" required>
          <el-input v-model="forceReason" type="textarea" placeholder="请填写强制移库原因" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="forceMoveDialog = false">取消</el-button>
        <el-button type="danger" @click="doForceMove" :disabled="!forceReason.trim()">确认强制移库</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { Search, Sort, Warning } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import request from '../api/request.js'
import { useUserStore } from '../stores/user.js'

const userStore = useUserStore()
const loading = ref(false)
const inventory = ref([])
const skuList = ref([])
const areaList = ref([])
const filter = ref({ batch_no: '', sku_id: '', location_id: '' })
const moveDialog = ref(false)
const forceMoveDialog = ref(false)
const moveForm = ref({ sku_id: '', from_location_id: '', to_location_id: '', batch_no: '', qty: 1 })
const fromLocationCapacity = ref(null)
const destLocationCapacity = ref(null)
const moveCapacityCheck = ref(null)
const forceReason = ref('')

function formatDate(d) {
  if (!d) return '-'
  return new Date(d).toLocaleDateString()
}
function isNearExpiry(d) {
  if (!d) return false
  const days = Math.ceil((new Date(d) - Date.now()) / 86400000)
  return days <= 7
}

async function loadFromLocationCapacity(locationId) {
  if (!locationId) {
    fromLocationCapacity.value = null
    return
  }
  try {
    fromLocationCapacity.value = await request.get(`/warehouse/areas/${locationId}/capacity`)
  } catch (e) {
    console.error('Failed to load from location capacity', e)
  }
}

async function loadDestLocationCapacity(locationId) {
  if (!locationId) {
    destLocationCapacity.value = null
    return
  }
  try {
    destLocationCapacity.value = await request.get(`/warehouse/areas/${locationId}/capacity`)
  } catch (e) {
    console.error('Failed to load location capacity', e)
  }
}

async function checkMoveCapacity() {
  if (!moveForm.value.to_location_id || !moveForm.value.qty || !moveForm.value.sku_id || !moveForm.value.from_location_id || !moveForm.value.batch_no) {
    moveCapacityCheck.value = null
    return
  }
  try {
    moveCapacityCheck.value = await request.post('/inventory/check-move-capacity', moveForm.value)
  } catch (e) {
    console.error('Capacity check failed', e)
  }
}

async function onFromLocationChange() {
  await loadFromLocationCapacity(moveForm.value.from_location_id)
  await checkMoveCapacity()
}

async function onDestLocationChange() {
  await loadDestLocationCapacity(moveForm.value.to_location_id)
  await checkMoveCapacity()
}

async function load() {
  loading.value = true
  const params = {}
  if (filter.value.batch_no) params.batch_no = filter.value.batch_no
  if (filter.value.sku_id) params.sku_id = filter.value.sku_id
  if (filter.value.location_id) params.location_id = filter.value.location_id
  inventory.value = await request.get('/inventory', { params })
  loading.value = false
}

async function doMove() {
  try {
    await request.post('/inventory/move', moveForm.value)
    ElMessage.success('移库成功')
    moveDialog.value = false
    resetMoveForm()
    load()
  } catch (err) {
    const detail = err.response?.data?.detail
    if (detail?.capacity_check) {
      moveCapacityCheck.value = detail.capacity_check
      if (userStore.isAdmin) {
        ElMessageBox.confirm(
          '目标库位容量不足，是否强制移库？',
          '容量超限',
          {
            confirmButtonText: '强制移库',
            cancelButtonText: '取消',
            type: 'warning',
          }
        ).then(() => {
          openForceMoveDialog()
        }).catch(() => {})
      }
    }
  }
}

function openForceMoveDialog() {
  forceReason.value = ''
  forceMoveDialog.value = true
}

async function doForceMove() {
  if (!forceReason.value.trim()) {
    ElMessage.warning('请填写强制移库原因')
    return
  }
  try {
    await request.post('/inventory/move-force', {
      move_data: moveForm.value,
      force_reason: forceReason.value
    })
    ElMessage.success('强制移库完成')
    forceMoveDialog.value = false
    moveDialog.value = false
    resetMoveForm()
    load()
  } catch (e) {
    console.error('Force move failed', e)
  }
}

function resetMoveForm() {
  moveForm.value = { sku_id: '', from_location_id: '', to_location_id: '', batch_no: '', qty: 1 }
  fromLocationCapacity.value = null
  destLocationCapacity.value = null
  moveCapacityCheck.value = null
}

onMounted(async () => {
  skuList.value = await request.get('/skus?limit=1000')
  areaList.value = await request.get('/warehouse/areas')
  load()
})
</script>

<style scoped>
.capacity-info {
  margin: 0 0 12px 100px;
  padding: 6px 12px;
  background: #f0f9eb;
  border-radius: 4px;
  font-size: 12px;
  color: #67c23a;
}
.capacity-info.over-capacity {
  background: #fef0f0;
  color: #f56c6c;
}
.capacity-warning {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0 0 12px 100px;
  padding: 8px 12px;
  background: #fef0f0;
  border-radius: 4px;
  color: #f56c6c;
  font-size: 13px;
}
.force-tag { margin-left: 6px; padding: 1px 6px; background: #fdf6ec; border: 1px solid #e6a23c; border-radius: 3px; color: #e6a23c; font-size: 11px; }
</style>

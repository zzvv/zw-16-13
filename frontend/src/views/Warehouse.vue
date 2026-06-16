<template>
  <div>
    <el-row justify="space-between" class="mb-4">
      <el-button type="primary" @click="dialogVisible = true" :icon="Plus">新增库区</el-button>
    </el-row>

    <el-table :data="areasWithCapacity" border v-loading="loading">
      <el-table-column prop="code" label="编码" width="100" />
      <el-table-column prop="name" label="名称" />
      <el-table-column prop="zone" label="区域" width="120">
        <template #default="{ row }">{{ zoneLabel(row.zone) }}</template>
      </el-table-column>
      <el-table-column prop="capacity" label="容量" width="80" />
      <el-table-column label="已用/容量" width="140">
        <template #default="{ row }">
          <span v-if="row.capacityDetail">
            {{ row.capacityDetail.used_qty }}/{{ row.capacity }}
            <span v-if="row.capacityDetail.force_used_qty > 0" class="force-tag">
              强制{{ row.capacityDetail.force_used_qty }}
            </span>
          </span>
          <span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column label="占用率" width="100">
        <template #default="{ row }">
          <el-progress v-if="row.capacityDetail" :percentage="row.capacityDetail.occupancy_rate" :color="getCapacityColor(row.capacityDetail.occupancy_rate)" :stroke-width="14" :text-inside="true" :format="p => p + '%'" />
          <span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column prop="x_coord" label="X" width="60" />
      <el-table-column prop="y_coord" label="Y" width="60" />
      <el-table-column prop="is_active" label="状态" width="80">
        <template #default="{ row }">
          <el-tag :type="row.is_active ? 'success' : 'info'">{{ row.is_active ? '启用' : '禁用' }}</el-tag>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" title="新增库区" width="500px">
      <el-form :model="form" label-width="80px">
        <el-form-item label="编码"><el-input v-model="form.code" /></el-form-item>
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="区域">
          <el-select v-model="form.zone" style="width: 100%">
            <el-option v-for="z in zones" :key="z.value" :label="z.label" :value="z.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="容量"><el-input-number v-model="form.capacity" :min="1" style="width: 100%" /></el-form-item>
        <el-form-item label="坐标X"><el-input-number v-model="form.x_coord" style="width: 100%" /></el-form-item>
        <el-form-item label="坐标Y"><el-input-number v-model="form.y_coord" style="width: 100%" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submit">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { Plus } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import request from '../api/request.js'

const loading = ref(false)
const areas = ref([])
const capacityMap = ref({})
const zones = ref([])
const dialogVisible = ref(false)
const form = ref({ code: '', name: '', zone: 'storage', capacity: 100, x_coord: 0, y_coord: 0 })

const areasWithCapacity = computed(() => {
  return areas.value.map(a => ({
    ...a,
    capacityDetail: capacityMap.value[a.id] || null
  }))
})

function zoneLabel(z) {
  const map = { receiving: '收货区', storage: '存储区', picking: '拣货区', packing: '包装区', shipping: '发货区', cold: '冷链区', dangerous: '危险品区' }
  return map[z] || z
}

function getCapacityColor(rate) {
  if (rate > 90) return '#f56c6c'
  if (rate > 70) return '#e6a23c'
  return '#67c23a'
}

async function load() {
  loading.value = true
  areas.value = await request.get('/warehouse/areas')
  zones.value = await request.get('/warehouse/zones')
  const capPromises = areas.value.map(a =>
    request.get(`/warehouse/areas/${a.id}/capacity`)
      .then(data => { capacityMap.value[a.id] = data })
      .catch(() => {})
  )
  await Promise.all(capPromises)
  loading.value = false
}

async function submit() {
  await request.post('/warehouse/areas', form.value)
  ElMessage.success('创建成功')
  dialogVisible.value = false
  load()
}

onMounted(load)
</script>

<style scoped>
.force-tag { margin-left: 4px; padding: 1px 6px; background: #fdf6ec; border: 1px solid #e6a23c; border-radius: 3px; color: #e6a23c; font-size: 11px; }
</style>

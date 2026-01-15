<script setup lang="ts">
/**
 * UsageChart - 用量图表组件
 * Requirements: 4.1, 4.2 - 实现折线图（每日趋势）和饼图（模型分布）
 */
import { computed, ref } from 'vue'
import { Line, Doughnut } from 'vue-chartjs'
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
  ArcElement,
  Filler,
  type TooltipItem
} from 'chart.js'
import { TrendingUp, PieChart, Clock } from 'lucide-vue-next'

// 注册 Chart.js 组件
ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
  ArcElement,
  Filler
)

export interface DailyData {
  date: string
  tokens: number
}

export interface HourlyData {
  hour: number
  tokens: number
}

export interface ModelData {
  model: string
  tokens: number
}

export interface UsageChartProps {
  /** 每日用量数据 */
  dailyData: DailyData[]
  /** 24小时用量数据 */
  hourlyData: HourlyData[]
  /** 模型用量分布数据 */
  modelData: ModelData[]
  /** 是否加载中 */
  loading?: boolean
}

const props = withDefaults(defineProps<UsageChartProps>(), {
  loading: false,
  dailyData: () => [],
  hourlyData: () => [],
  modelData: () => []
})

// 当前显示的图表类型
const activeChart = ref<'hourly' | 'line' | 'pie'>('hourly')

// 颜色配置
const chartColors = [
  'rgb(59, 130, 246)',   // blue
  'rgb(34, 197, 94)',    // green
  'rgb(168, 85, 247)',   // purple
  'rgb(249, 115, 22)',   // orange
  'rgb(236, 72, 153)',   // pink
  'rgb(20, 184, 166)',   // teal
  'rgb(245, 158, 11)',   // amber
  'rgb(99, 102, 241)',   // indigo
]

const chartColorsAlpha = chartColors.map(c => c.replace('rgb', 'rgba').replace(')', ', 0.2)'))

/**
 * 折线图数据
 */
const lineChartData = computed(() => ({
  labels: props.dailyData.map(d => formatDate(d.date)),
  datasets: [
    {
      label: 'Token 用量',
      data: props.dailyData.map(d => d.tokens),
      borderColor: 'rgb(59, 130, 246)',
      backgroundColor: 'rgba(59, 130, 246, 0.1)',
      fill: true,
      tension: 0.3,
      pointRadius: 4,
      pointHoverRadius: 6
    }
  ]
}))

/**
 * 24小时趋势图数据
 */
const hourlyChartData = computed(() => ({
  labels: props.hourlyData.map(d => `${d.hour}:00`),
  datasets: [
    {
      label: 'Token 用量',
      data: props.hourlyData.map(d => d.tokens),
      borderColor: 'rgb(34, 197, 94)',
      backgroundColor: 'rgba(34, 197, 94, 0.1)',
      fill: true,
      tension: 0.3,
      pointRadius: 3,
      pointHoverRadius: 5
    }
  ]
}))

/**
 * 24小时趋势图配置
 */
const hourlyChartOptions = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: {
      display: false
    },
    tooltip: {
      backgroundColor: 'rgba(0, 0, 0, 0.8)',
      titleColor: '#fff',
      bodyColor: '#fff',
      padding: 12,
      cornerRadius: 8,
      callbacks: {
        title: (items: TooltipItem<'line'>[]) => {
          const hour = items[0]?.label || ''
          return `${hour}`
        },
        label: (context: TooltipItem<'line'>) => {
          const value = context.parsed.y ?? 0
          return `Token: ${value.toLocaleString()}`
        }
      }
    }
  },
  scales: {
    x: {
      grid: {
        display: false
      },
      ticks: {
        color: 'rgb(107, 114, 128)',
        maxRotation: 0,
        callback: function(_value: string | number, index: number) {
          // 只显示部分标签避免拥挤
          return index % 3 === 0 ? `${index}:00` : ''
        }
      }
    },
    y: {
      beginAtZero: true,
      grid: {
        color: 'rgba(0, 0, 0, 0.05)'
      },
      ticks: {
        color: 'rgb(107, 114, 128)',
        callback: (value: string | number) => {
          const numValue = typeof value === 'string' ? parseFloat(value) : value
          if (numValue >= 1000000) return (numValue / 1000000).toFixed(1) + 'M'
          if (numValue >= 1000) return (numValue / 1000).toFixed(0) + 'K'
          return numValue
        }
      }
    }
  }
}))

/**
 * 折线图配置
 */
const lineChartOptions = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: {
      display: false
    },
    tooltip: {
      backgroundColor: 'rgba(0, 0, 0, 0.8)',
      titleColor: '#fff',
      bodyColor: '#fff',
      padding: 12,
      cornerRadius: 8,
      callbacks: {
        label: (context: TooltipItem<'line'>) => {
          const value = context.parsed.y ?? 0
          return `Token: ${value.toLocaleString()}`
        }
      }
    }
  },
  scales: {
    x: {
      grid: {
        display: false
      },
      ticks: {
        color: 'rgb(107, 114, 128)'
      }
    },
    y: {
      beginAtZero: true,
      grid: {
        color: 'rgba(0, 0, 0, 0.05)'
      },
      ticks: {
        color: 'rgb(107, 114, 128)',
        callback: (value: string | number) => {
          const numValue = typeof value === 'string' ? parseFloat(value) : value
          if (numValue >= 1000000) return (numValue / 1000000).toFixed(1) + 'M'
          if (numValue >= 1000) return (numValue / 1000).toFixed(0) + 'K'
          return numValue
        }
      }
    }
  }
}))

/**
 * 饼图数据
 */
const doughnutChartData = computed(() => ({
  labels: props.modelData.map(d => d.model),
  datasets: [
    {
      data: props.modelData.map(d => d.tokens),
      backgroundColor: chartColorsAlpha.slice(0, props.modelData.length),
      borderColor: chartColors.slice(0, props.modelData.length),
      borderWidth: 2,
      hoverOffset: 4
    }
  ]
}))

/**
 * 饼图配置
 */
const doughnutChartOptions = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: {
      position: 'right' as const,
      labels: {
        color: 'rgb(55, 65, 81)',
        padding: 16,
        usePointStyle: true,
        pointStyle: 'circle'
      }
    },
    tooltip: {
      backgroundColor: 'rgba(0, 0, 0, 0.8)',
      titleColor: '#fff',
      bodyColor: '#fff',
      padding: 12,
      cornerRadius: 8,
      callbacks: {
        label: (context: TooltipItem<'doughnut'>) => {
          const total = (context.dataset.data as number[]).reduce((a: number, b: number) => a + b, 0)
          const value = context.parsed
          const percentage = ((value / total) * 100).toFixed(1)
          return `${context.label}: ${value.toLocaleString()} (${percentage}%)`
        }
      }
    }
  }
}))

/**
 * 格式化日期显示
 */
function formatDate(dateStr: string): string {
  const date = new Date(dateStr)
  return `${date.getMonth() + 1}/${date.getDate()}`
}

/**
 * 是否有数据
 */
const hasHourlyData = computed(() => props.hourlyData.some(d => d.tokens > 0))
const hasLineData = computed(() => props.dailyData.length > 0)
const hasPieData = computed(() => props.modelData.length > 0)
</script>

<template>
  <div class="rounded-lg border border-border bg-background p-4">
    <!-- 图表切换标签 -->
    <div class="flex items-center gap-2 mb-4">
      <button
        :class="[
          'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium transition-colors',
          activeChart === 'hourly'
            ? 'bg-primary text-primary-foreground'
            : 'bg-muted text-muted-foreground hover:bg-accent hover:text-accent-foreground'
        ]"
        @click="activeChart = 'hourly'"
      >
        <Clock class="h-4 w-4" />
        当日趋势
      </button>
      <button
        :class="[
          'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium transition-colors',
          activeChart === 'line'
            ? 'bg-primary text-primary-foreground'
            : 'bg-muted text-muted-foreground hover:bg-accent hover:text-accent-foreground'
        ]"
        @click="activeChart = 'line'"
      >
        <TrendingUp class="h-4 w-4" />
        每日趋势
      </button>
      <button
        :class="[
          'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium transition-colors',
          activeChart === 'pie'
            ? 'bg-primary text-primary-foreground'
            : 'bg-muted text-muted-foreground hover:bg-accent hover:text-accent-foreground'
        ]"
        @click="activeChart = 'pie'"
      >
        <PieChart class="h-4 w-4" />
        模型分布
      </button>
    </div>

    <!-- 图表容器 -->
    <div class="h-72">
      <!-- Loading state -->
      <div v-if="loading" class="h-full flex items-center justify-center">
        <div class="flex items-center gap-2 text-muted-foreground">
          <div class="h-5 w-5 animate-spin rounded-full border-2 border-primary border-t-transparent" />
          <span>加载中...</span>
        </div>
      </div>

      <!-- 24小时趋势图 -->
      <template v-else-if="activeChart === 'hourly'">
        <div v-if="hasHourlyData" class="h-full">
          <Line :data="hourlyChartData" :options="hourlyChartOptions" />
        </div>
        <div v-else class="h-full flex items-center justify-center text-muted-foreground">
          暂无当日用量数据
        </div>
      </template>

      <!-- 每日折线图 -->
      <template v-else-if="activeChart === 'line'">
        <div v-if="hasLineData" class="h-full">
          <Line :data="lineChartData" :options="lineChartOptions" />
        </div>
        <div v-else class="h-full flex items-center justify-center text-muted-foreground">
          暂无每日用量数据
        </div>
      </template>

      <!-- 饼图 -->
      <template v-else>
        <div v-if="hasPieData" class="h-full">
          <Doughnut :data="doughnutChartData" :options="doughnutChartOptions" />
        </div>
        <div v-else class="h-full flex items-center justify-center text-muted-foreground">
          暂无模型分布数据
        </div>
      </template>
    </div>
  </div>
</template>

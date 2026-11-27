import { useState } from 'react'
import { Button, Modal, Typography, Space } from 'antd'
import { SmileOutlined, UserAddOutlined, ArrowLeftOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import useStore from '../store/useStore'
import { faceLoginAccessibility, faceRegisterAccessibility } from '../api'
import FaceCamera from '../components/FaceCamera'

const { Title, Paragraph } = Typography

// 脑机 app 读取的 sessionStorage 会话契约（key 名来自预编译 bundle）
const SESSION_KEY = 'ssvep:algorithm-session:v1'
const SOURCE_KEY = 'ssvep:manual-source'

// 把刷脸获得的身份写入 sessionStorage，让脑机 iframe 复用（跳过匿名 /session）
function handoffToBci(data) {
  try {
    sessionStorage.setItem(SOURCE_KEY, data.student_id)
    sessionStorage.setItem(SESSION_KEY, JSON.stringify({
      student_id: data.student_id,
      student_name: data.student_name,
      access_token: data.access_token,
      source: data.student_id,
    }))
  } catch { /* sessionStorage 不可用时忽略，脑机 app 会退回匿名流程 */ }
}

// 已画像的返回用户：直接补齐 store 并进入主界面（跳过画像）
function enterProfiled(data) {
  const store = useStore.getState()
  store.clearChatHistory()
  store.setStudentId(data.student_id)
  store.setStudentName(data.student_name)
  store.setStudentProfile(data.profile || {})
  store.setRegisterDate(data.register_date || '')
  store.setQuestionnaireComplete(true)
  store.setToken(data.access_token)
  store.setCurrentStep(1)
  store.setLearningPath([])
  store.setResources({})
  store.setCurrentKp(null)
  store.setPendingKpId(null)
  store.setPendingChapterId(null)
  store.setMasteryData({})
  store.setProgress(0)
  store.setGapCount(0)
  store.setDueReviewCount(0)
  useStore.setState({ user: { name: data.student_name }, course: (data.profile || {}).course })
}

export default function AccessibleFaceLoginPage() {
  const navigate = useNavigate()
  const [mode, setMode] = useState(null) // null | 'login' | 'register'
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const onCapture = async (blob) => {
    if (!blob || loading) return
    setLoading(true)
    setError('')
    try {
      const { data } = mode === 'login'
        ? await faceLoginAccessibility(blob)
        : await faceRegisterAccessibility(blob)
      if (data.success) {
        if (mode === 'login' && data.already_profiled) {
          enterProfiled(data)
          navigate('/dashboard', { replace: true })
        } else {
          handoffToBci(data)
          navigate('/accessibility', { replace: true })
        }
      } else {
        setError(data.message || '操作失败')
      }
    } catch {
      setError('请求失败，请检查服务是否已启动')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main style={{
      minHeight: '100vh', background: '#111820', color: '#E8EDF2',
      display: 'flex', flexDirection: 'column', alignItems: 'center',
      justifyContent: 'center', padding: 32, boxSizing: 'border-box',
    }}>
      <Button size="large" icon={<ArrowLeftOutlined />}
        onClick={() => { if (mode) { setMode(null); setError('') } else navigate('/') }}
        style={{ position: 'fixed', top: 20, left: 20, zIndex: 10 }}>
        {mode ? '返回' : '返回模式选择'}
      </Button>

      <Title level={1} style={{ color: '#E8EDF2', fontSize: 44, marginBottom: 8 }}>残障模式 · 刷脸登录</Title>
      <Paragraph style={{ color: '#9FB0BF', fontSize: 20, marginBottom: 40 }}>无需输入，用你的脸即可进入学习</Paragraph>

      {!mode ? (
        <Space direction="vertical" size={24} style={{ width: 380 }}>
          <Button size="large" block type="primary" icon={<SmileOutlined />}
            style={{ height: 76, fontSize: 26, borderRadius: 16 }}
            onClick={() => setMode('login')}>
            刷脸登录
          </Button>
          <Button size="large" block icon={<UserAddOutlined />}
            style={{ height: 76, fontSize: 26, borderRadius: 16 }}
            onClick={() => setMode('register')}>
            刷脸注册
          </Button>
        </Space>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16 }}>
          <FaceCamera
            onCapture={onCapture}
            captureLabel={loading ? '识别中…' : (mode === 'login' ? '拍照登录' : '拍照注册')}
            width={420}
          />
          <Paragraph style={{ color: '#9FB0BF', fontSize: 16, margin: 0 }}>
            {mode === 'login' ? '首次使用？请返回选择「刷脸注册」' : '拍一张正脸照即可注册并进入'}
          </Paragraph>
        </div>
      )}

      <Modal open={!!error} title="提示" centered
        footer={<Button key="ok" type="primary" size="large" onClick={() => setError('')}>知道了</Button>}
        onCancel={() => setError('')}>
        <Paragraph style={{ fontSize: 18 }}>{error}</Paragraph>
      </Modal>
    </main>
  )
}

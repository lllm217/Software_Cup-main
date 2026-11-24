import React, { useState } from 'react'
import { Card, Button, Typography, Input, message, Space, Tag, Alert, Segmented } from 'antd'
import { ThunderboltOutlined, UserOutlined, LockOutlined, RocketOutlined, SmileOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import useStore from '../store/useStore'
import { login, register, faceLogin } from '../api'
import FaceCamera from '../components/FaceCamera'

const { Title, Paragraph, Link } = Typography

export default function HomePage() {
  const { switchStudent, setToken, setRole, setStudentId, setStudentName } = useStore()
  const navigate = useNavigate()

  const [mode, setMode] = useState('login')        // 'login' | 'register'
  const [tab, setTab] = useState('password')       // 'password' | 'face'（仅登录态）
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [role, setRoleState] = useState('student') // 'student' | 'teacher'（仅注册态）

  const switchMode = (m) => {
    setMode(m)
    setError('')
    setPassword('')
    setConfirm('')
    if (m === 'register') setTab('password')
  }

  // 登录成功后的统一处理（密码/人脸共用，按角色分流）
  const afterLogin = (u, data) => {
    setToken(data.access_token || '')
    setRole(data.role || 'student')
    if (data.role === 'teacher') {
      setStudentId(data.student_id || ('teacher_' + u))
      setStudentName(u)
      navigate('/teacher')
    } else {
      switchStudent(u)
      navigate('/main')
    }
  }

  const handleLogin = async () => {
    const u = username.trim()
    if (!u || !password) { setError('请输入用户名和密码'); return }
    setError(''); setLoading(true)
    try {
      const { data } = await login(u, password)
      if (data.success) {
        afterLogin(u, data)
        message.success(`欢迎回来，${u}${data.role === 'teacher' ? '老师' : ''}！`)
      } else {
        setError(data.message || '登录失败')
      }
    } catch {
      setError('登录请求失败，请检查服务是否已启动')
    } finally {
      setLoading(false)
    }
  }

  // 人脸登录：拍照即验证
  const handleFaceLogin = async (blob) => {
    const u = username.trim()
    if (!u) { setError('请先输入用户名'); return }
    if (!blob) return
    setError(''); setLoading(true)
    try {
      const { data } = await faceLogin(u, blob)
      if (data.success) {
        afterLogin(u, data)
        message.success(`人脸登录成功，欢迎回来，${u}！`)
      } else {
        setError(data.message || '人脸登录失败')
      }
    } catch {
      setError('人脸登录请求失败，请检查服务是否已启动')
    } finally {
      setLoading(false)
    }
  }

  const handleRegister = async () => {
    const u = username.trim()
    if (!u || !password) { setError('请填写完整的注册信息'); return }
    if (password.length < 6) { setError('密码至少需要 6 位'); return }
    if (password !== confirm) { setError('两次输入的密码不一致'); return }
    setError(''); setLoading(true)
    try {
      const { data } = await register(u, password, role)
      if (data.success) {
        message.success('注册成功，请登录')
        switchMode('login')
      } else {
        setError(data.message || '注册失败')
      }
    } catch {
      setError('注册请求失败，请检查服务是否已启动')
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = () => {
    if (mode === 'login') handleLogin()
    else handleRegister()
  }

  return (
    <div style={{ minHeight: 'calc(100vh - 64px)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '24px 48px' }}>
      <Card className="glass-card" style={{ textAlign: 'center', maxWidth: 460, width: '100%' }}>
        <ThunderboltOutlined style={{ fontSize: 56, color: '#0EA5E9', marginBottom: 16 }} />
        <Title level={2} style={{ marginBottom: 4 }}>智育万象</Title>
        <Space size={6} style={{ marginBottom: 12 }}>
          <Tag color="blue">人工智能导论</Tag>
          <Tag color="cyan">AI 多智能体系统</Tag>
        </Space>
        <Paragraph type="secondary" style={{ fontSize: 14, marginBottom: 20 }}>
          基于大模型的个性化资源生成与学习多智能体系统
        </Paragraph>

        {/* 登录方式切换（仅登录态） */}
        {mode === 'login' && (
          <Segmented
            block
            style={{ marginBottom: 12 }}
            value={tab}
            onChange={(v) => { setTab(v); setError('') }}
            options={[
              { label: '密码登录', value: 'password', icon: <LockOutlined /> },
              { label: '人脸登录', value: 'face', icon: <SmileOutlined /> },
            ]}
          />
        )}

        {/* 身份切换（仅注册态） */}
        {mode === 'register' && (
          <Segmented
            block
            style={{ marginBottom: 12 }}
            value={role}
            onChange={setRoleState}
            options={[{ label: '学生', value: 'student' }, { label: '教师', value: 'teacher' }]}
          />
        )}

        <Space direction="vertical" size={12} style={{ width: '100%' }}>
          <Input
            size="large"
            placeholder="用户名"
            value={username}
            onChange={(e) => { setUsername(e.target.value); setError('') }}
            prefix={<UserOutlined />}
            autoComplete="username"
            name="username"
            style={{ fontSize: 16 }}
          />

          {tab === 'password' && (
            <>
              <Input.Password
                size="large"
                placeholder="密码"
                value={password}
                onChange={(e) => { setPassword(e.target.value); setError('') }}
                onPressEnter={handleSubmit}
                prefix={<LockOutlined />}
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                name="password"
                style={{ fontSize: 16 }}
              />
              {mode === 'register' && (
                <Input.Password
                  size="large"
                  placeholder="确认密码"
                  value={confirm}
                  onChange={(e) => { setConfirm(e.target.value); setError('') }}
                  onPressEnter={handleSubmit}
                  prefix={<LockOutlined />}
                  autoComplete="new-password"
                  name="confirm"
                  style={{ fontSize: 16 }}
                />
              )}
              <Button
                type="primary" size="large" block loading={loading}
                onClick={handleSubmit} icon={<RocketOutlined />}
                style={{ height: 48, fontSize: 16 }}
              >
                {mode === 'login' ? '登录' : '注册'}
              </Button>
            </>
          )}

          {tab === 'face' && (
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4 }}>
              <FaceCamera onCapture={handleFaceLogin} captureLabel={loading ? '验证中…' : '刷脸登录'} width={300} />
              <Paragraph type="secondary" style={{ fontSize: 12, marginBottom: 0 }}>
                未录入人脸？先用密码登录，到「个人资料」录入人脸
              </Paragraph>
            </div>
          )}

          {error && <Alert type="error" message={error} showIcon style={{ textAlign: 'left' }} />}
        </Space>

        {mode === 'login' ? (
          <div style={{ marginTop: 16, color: '#6B7280', fontSize: 13 }}>
            还没有账号？<Link onClick={() => switchMode('register')}>立即注册</Link>
          </div>
        ) : (
          <div style={{ marginTop: 16, color: '#6B7280', fontSize: 13 }}>
            已有账号？<Link onClick={() => switchMode('login')}>直接登录</Link>
          </div>
        )}
      </Card>
    </div>
  )
}

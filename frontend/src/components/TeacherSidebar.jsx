import React from 'react'
import { Menu, Button } from 'antd'
import { DashboardOutlined, MessageOutlined, LogoutOutlined } from '@ant-design/icons'
import { useNavigate, useLocation } from 'react-router-dom'
import useStore from '../store/useStore'

const MENU_ITEMS = [
  { key: '/teacher', icon: <DashboardOutlined />, label: '工作台' },
  { key: '/teacher/messages', icon: <MessageOutlined />, label: '私信' },
]

export default function TeacherSidebar() {
  const navigate = useNavigate()
  const location = useLocation()
  const { clearToken, user } = useStore()

  const logout = () => {
    clearToken()
    localStorage.removeItem('role')
    navigate('/')
  }

  return (
    <div style={{ height: '100vh', display: 'flex', flexDirection: 'column', padding: '16px 12px' }}>
      <Menu
        mode="inline"
        selectedKeys={[location.pathname]}
        onClick={({ key }) => navigate(key)}
        items={MENU_ITEMS}
        style={{ background: 'transparent', border: 'none', flex: 1 }}
      />
      <div style={{ padding: 12, borderRadius: 12, background: 'rgba(0,0,0,0.04)', border: '1px solid rgba(0,0,0,0.1)' }}>
        <div style={{ fontWeight: 700, fontSize: 14, marginBottom: 8 }}>{user.name}（教师）</div>
        <Button block size="small" icon={<LogoutOutlined />} onClick={logout}>退出登录</Button>
      </div>
    </div>
  )
}

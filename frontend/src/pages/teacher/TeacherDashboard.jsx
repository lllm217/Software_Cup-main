import React, { useEffect, useState } from 'react'
import { Card, Button, Modal, Input, message, Space, Empty, Tag } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import useStore from '../../store/useStore'
import { getTeacherClasses, createClass } from '../../api'
import FaceEnrollCard from '../../components/FaceEnrollCard'

export default function TeacherDashboard() {
  const navigate = useNavigate()
  const teacherId = useStore((s) => s.studentId)
  const username = useStore((s) => s.user.name)
  const [classes, setClasses] = useState([])
  const [loading, setLoading] = useState(false)
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [course, setCourse] = useState('人工智能导论')

  const load = () => {
    if (!teacherId) return
    setLoading(true)
    getTeacherClasses(teacherId)
      .then((res) => setClasses(res.data.items || []))
      .catch(() => message.error('获取班级列表失败'))
      .finally(() => setLoading(false))
  }
  useEffect(load, [teacherId])

  const handleCreate = async () => {
    if (!name.trim()) { message.warning('请输入班级名'); return }
    try {
      const { data } = await createClass(teacherId, name.trim(), course, '')
      message.success(`班级已创建，加入码：${data.join_code}`)
      setOpen(false)
      setName('')
      load()
    } catch { message.error('创建班级失败') }
  }

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
        <h2 style={{ margin: 0 }}>我的班级</h2>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>创建班级</Button>
      </div>
      {classes.length === 0 && !loading ? (
        <Empty description="暂无班级，点击右上角创建" />
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: 16 }}>
          {classes.map((c) => (
            <Card
              key={c.id}
              hoverable
              onClick={() => navigate(`/teacher/class/${c.id}`)}
              actions={[<span key="m">成员 {c.member_count}</span>, <span key="p">待审批 {c.pending_count}</span>]}
            >
              <div style={{ fontWeight: 700, fontSize: 16 }}>{c.name}</div>
              <Tag style={{ marginTop: 8 }}>{c.course}</Tag>
              <div style={{ color: '#6B7280', fontSize: 12, marginTop: 8 }}>加入码：{c.join_code}</div>
            </Card>
          ))}
        </div>
      )}
      <div style={{ marginTop: 16 }}>
        <FaceEnrollCard username={username} />
      </div>
      <Modal title="创建班级" open={open} onOk={handleCreate} onCancel={() => setOpen(false)}>
        <Space direction="vertical" style={{ width: '100%' }}>
          <Input placeholder="班级名" value={name} onChange={(e) => setName(e.target.value)} />
          <Input placeholder="课程（默认 人工智能导论）" value={course} onChange={(e) => setCourse(e.target.value)} />
        </Space>
      </Modal>
    </div>
  )
}

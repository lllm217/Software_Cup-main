import React, { useEffect, useState } from 'react'
import { Card, Tabs, Table, Button, Tag, message, Upload, Space, Statistic, Empty } from 'antd'
import { UploadOutlined, CheckOutlined, CloseOutlined, PlusOutlined } from '@ant-design/icons'
import { useParams } from 'react-router-dom'
import useStore from '../../store/useStore'
import {
  getClassMembers, getClassStudents, getClassStats, reviewMember, approveAllMembers,
  getClassMaterials, uploadMaterial, getClassTests, getTestSubmissions,
} from '../../api'
import TestBuilderModal from './TestBuilderModal'

export default function ClassDetail() {
  const { id } = useParams()
  const teacherId = useStore((s) => s.studentId)
  const [members, setMembers] = useState([])
  const [students, setStudents] = useState([])
  const [stats, setStats] = useState({})
  const [materials, setMaterials] = useState([])
  const [tests, setTests] = useState([])
  const [builderOpen, setBuilderOpen] = useState(false)

  const loadAll = () => {
    getClassMembers(id).then((r) => setMembers(r.data.items || []))
    getClassStudents(id).then((r) => setStudents(r.data.items || []))
    getClassStats(id).then((r) => setStats(r.data))
    getClassMaterials(id).then((r) => setMaterials(r.data.items || []))
    getClassTests(id).then((r) => setTests(r.data.items || []))
  }
  useEffect(loadAll, [id])

  const review = async (sid, action) => {
    await reviewMember(id, sid, action, teacherId)
    message.success('已处理')
    loadAll()
  }

  const approveAll = async () => {
    const r = await approveAllMembers(id, teacherId)
    message.success(`已通过 ${r.data.approved} 人`)
    loadAll()
  }

  const upload = async (file) => {
    await uploadMaterial(id, teacherId, file)
    message.success('上传成功')
    loadAll()
    return false
  }

  const pending = members.filter((m) => m.status === 'pending')
  const memberColumns = [
    { title: '学生', dataIndex: 'student_name', key: 'student_name' },
    { title: '进度', dataIndex: 'progress', key: 'progress', render: (v) => `${v}%` },
    { title: '正确率', dataIndex: 'accuracy', key: 'accuracy', render: (v) => `${v}%` },
    { title: '最近学习', dataIndex: 'last_active', key: 'last_active' },
  ]
  const pendingColumns = [
    { title: '学生', dataIndex: 'student_name', key: 'student_name' },
    { title: '操作', key: 'op', render: (_, m) => (
        <Space>
          <Button size="small" icon={<CheckOutlined />} onClick={() => review(m.student_id, 'approve')}>同意</Button>
          <Button size="small" danger icon={<CloseOutlined />} onClick={() => review(m.student_id, 'reject')}>拒绝</Button>
        </Space>
      ) },
  ]

  return (
    <div>
      <div style={{ display: 'flex', gap: 16, marginBottom: 16 }}>
        <Card size="small"><Statistic title="学生数" value={stats.member_count || 0} /></Card>
        <Card size="small"><Statistic title="平均进度" value={stats.avg_progress || 0} suffix="%" /></Card>
        <Card size="small"><Statistic title="平均正确率" value={stats.avg_accuracy || 0} suffix="%" /></Card>
      </div>
      <Tabs
        items={[
          {
            key: 'students', label: '学生统计',
            children: <Table rowKey="student_id" size="small" columns={memberColumns} dataSource={students} />,
          },
          {
            key: 'approve', label: `待审批（${pending.length}）`,
            children: (
              <Space direction="vertical" style={{ width: '100%' }}>
                {pending.length > 0 && <Button type="primary" icon={<PlusOutlined />} onClick={approveAll}>一键通过全部</Button>}
                <Table rowKey="student_id" size="small" columns={pendingColumns} dataSource={pending} />
              </Space>
            ),
          },
          {
            key: 'materials', label: '班级资料',
            children: (
              <Space direction="vertical" style={{ width: '100%' }}>
                <Upload beforeUpload={upload} showUploadList={false}>
                  <Button icon={<UploadOutlined />}>上传资料（word/pdf 等）</Button>
                </Upload>
                <ListMaterials materials={materials} />
              </Space>
            ),
          },
          {
            key: 'tests', label: '测试',
            children: (
              <Space direction="vertical" style={{ width: '100%' }}>
                <Button type="primary" icon={<PlusOutlined />} onClick={() => setBuilderOpen(true)}>发布测试</Button>
                <TestList tests={tests} />
              </Space>
            ),
          },
        ]}
      />
      <TestBuilderModal open={builderOpen} classId={id} course="人工智能导论" onClose={() => setBuilderOpen(false)} onPublished={loadAll} />
    </div>
  )
}

function ListMaterials({ materials }) {
  if (materials.length === 0) return <Empty description="暂无资料" />
  return (
    <div>
      {materials.map((m) => (
        <div key={m.id} style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 0', borderBottom: '1px solid rgba(0,0,0,0.06)' }}>
          <a href={`/api/teacher/materials/${m.id}/download`} target="_blank" rel="noreferrer">{m.title}</a>
          <Tag>{m.file_type}</Tag>
        </div>
      ))}
    </div>
  )
}

function TestList({ tests }) {
  const [subs, setSubs] = useState({})
  const openSubs = async (testId) => {
    const r = await getTestSubmissions(testId)
    setSubs((s) => ({ ...s, [testId]: r.data.items || [] }))
  }
  if (tests.length === 0) return <Empty description="暂无测试" />
  return (
    <div>
      {tests.map((t) => (
        <Card key={t.id} size="small" style={{ marginBottom: 8 }} title={t.title}
          extra={<Button size="small" onClick={() => openSubs(t.id)}>查看成绩</Button>}>
          {(subs[t.id] || []).map((s) => (
            <div key={s.student_id}>{s.student_name}：{s.accuracy}%（{s.correct}/{s.total}）</div>
          ))}
        </Card>
      ))}
    </div>
  )
}

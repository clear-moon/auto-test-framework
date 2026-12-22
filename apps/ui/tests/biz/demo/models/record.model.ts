/** 记录状态取值。 */
export type RecordStatus = 'active' | 'archived' | 'draft';

/** 列表检索条件。 */
export interface RecordQuery {
  keyword?: string;
  status?: RecordStatus | 'all';
}

/** 新建记录输入。 */
export interface CreateRecordInput {
  title: string;
  category: string;
  owner: string;
}

/** 从列表页读取的单行记录展示数据。 */
export interface DemoRecordRow {
  title: string;
  category: string;
  status: string;
  owner: string;
}

/** 记录列表页快照。 */
export interface RecordListSnapshot {
  currentUser: string;
  total: number;
  rows: DemoRecordRow[];
}

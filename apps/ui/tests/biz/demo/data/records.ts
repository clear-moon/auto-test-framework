import type { CreateRecordInput, RecordQuery } from '../models/record.model.js';

/** mock 服务内置的合成记录条数，新建后应递增 1。 */
export const SEED_RECORD_COUNT = 6;

/** 单条数据驱动检索用例。 */
export interface RecordSearchCase {
  readonly name: string;
  readonly query: RecordQuery;
  readonly expectedTitles: readonly string[];
}

export const RECORD_SEARCH_CASES: readonly RecordSearchCase[] = [
  {
    name: '按关键词「季度」过滤',
    query: { keyword: '季度' },
    expectedTitles: ['Q1 季度经营简报', 'Q2 季度经营简报', '季度素材包']
  },
  {
    name: '按状态「已归档」过滤',
    query: { status: 'archived' },
    expectedTitles: ['年度归档清单', '素材归档索引']
  }
];

export const CREATE_RECORD_CASE: CreateRecordInput = {
  title: '新建演示记录-001',
  category: '文档',
  owner: '演示管理员'
};

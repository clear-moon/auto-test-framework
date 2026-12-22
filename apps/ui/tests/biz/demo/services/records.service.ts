import type {
  CreateRecordInput,
  RecordListSnapshot,
  RecordQuery
} from '../models/record.model.js';
import type { RecordsPage } from '../pages/records.page.js';

export class RecordsService {
  constructor(private readonly recordsPage: RecordsPage) {}

  /** 打开记录页并按条件检索，返回列表快照。 */
  async search(query: RecordQuery): Promise<RecordListSnapshot> {
    await this.recordsPage.goto();
    await this.recordsPage.search(query);
    return this.snapshot();
  }

  /** 打开记录页并新建记录，返回创建后的列表快照。 */
  async create(input: CreateRecordInput): Promise<RecordListSnapshot> {
    await this.recordsPage.goto();
    await this.recordsPage.createRecord(input);
    return this.snapshot();
  }

  /** 读取当前页面快照：当前用户、总数与数据行。 */
  private async snapshot(): Promise<RecordListSnapshot> {
    const [currentUser, total, rows] = await Promise.all([
      this.recordsPage.readCurrentUser(),
      this.recordsPage.readTotal(),
      this.recordsPage.readRows()
    ]);
    return { currentUser, total, rows };
  }
}

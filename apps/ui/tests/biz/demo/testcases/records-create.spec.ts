import { test } from '../fixtures/demo.fixture.js';
import { expectRecordCreated } from '../assertions/demo.assertions.js';
import { DEMO_ACCOUNTS } from '../data/accounts.js';
import { CREATE_RECORD_CASE, SEED_RECORD_COUNT } from '../data/records.js';

test.describe('Demo 记录新建', () => {
  test('已登录态新建记录并回显到列表首行', async ({ recordsService }) => {
    const snapshot = await recordsService.create(CREATE_RECORD_CASE);
    expectRecordCreated(snapshot, {
      currentUser: DEMO_ACCOUNTS.admin.displayName,
      title: CREATE_RECORD_CASE.title,
      category: CREATE_RECORD_CASE.category,
      owner: CREATE_RECORD_CASE.owner,
      previousTotal: SEED_RECORD_COUNT
    });
  });
});

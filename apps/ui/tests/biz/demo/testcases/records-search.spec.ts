import { test } from '../fixtures/demo.fixture.js';
import { expectRecordSearchResult } from '../assertions/demo.assertions.js';
import { DEMO_ACCOUNTS } from '../data/accounts.js';
import { RECORD_SEARCH_CASES } from '../data/records.js';

test.describe('Demo 记录检索（数据驱动）', () => {
  for (const searchCase of RECORD_SEARCH_CASES) {
    test(`已登录态检索：${searchCase.name}`, async ({ recordsService }) => {
      const snapshot = await recordsService.search(searchCase.query);
      expectRecordSearchResult(snapshot, {
        currentUser: DEMO_ACCOUNTS.admin.displayName,
        expectedTitles: searchCase.expectedTitles
      });
    });
  }
});

import test from 'node:test';
import assert from 'node:assert/strict';
import {
  pruneSelectionToVisible,
  toggleSelectionId,
  toggleAllOnPageSelection,
} from './useBulkSelection.js';

for (const section of ['Orders', 'Customers', 'Products', 'Inventory']) {
  test(`${section}: select one, select multiple, select all on page, deselect one, clear, and change pages`, () => {
    const page1Ids = [101, 102, 103, 104];
    const page2Ids = [201, 202, 203, 204];

    // 1. Select one record
    let selected = toggleSelectionId([], 101);
    assert.deepEqual(selected, [101]);

    // 2. Select multiple records
    selected = toggleSelectionId(selected, 103);
    assert.deepEqual(selected, [101, 103]);

    // 3. Select all on current page
    selected = toggleAllOnPageSelection(selected, page1Ids);
    assert.deepEqual(selected, [101, 102, 103, 104]);

    // 4. Deselect one record
    selected = toggleSelectionId(selected, 102);
    assert.deepEqual(selected, [101, 103, 104]);

    // 5. Select all again when partially selected -> selects all on current page, then toggle again -> clears
    selected = toggleAllOnPageSelection(selected, page1Ids);
    assert.deepEqual(selected, [101, 102, 103, 104]);
    selected = toggleAllOnPageSelection(selected, page1Ids);
    assert.deepEqual(selected, []);

    // 6. Change pages: selections from page 1 are pruned when page 2 is displayed
    selected = toggleAllOnPageSelection([], page1Ids);
    assert.deepEqual(selected, page1Ids);
    selected = pruneSelectionToVisible(selected, page2Ids);
    assert.deepEqual(selected, []);

    // 7. Mixed filter change: only records still visible on the page remain selected
    selected = [201, 202, 203];
    selected = pruneSelectionToVisible(selected, [202, 204]);
    assert.deepEqual(selected, [202]);
  });
}

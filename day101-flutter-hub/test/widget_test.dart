// アプリハブの起動スモークテスト
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:day101_app_hub/main.dart';

void main() {
  testWidgets('ハブが起動してタイトルが出る', (WidgetTester tester) async {
    // テストではSharedPreferencesをモックして実機保存に触れないようにする
    SharedPreferences.setMockInitialValues({});

    await tester.pumpWidget(const HubApp());
    await tester.pump(); // 初回ビルド（読み込み中はインジケータが回るのでpumpAndSettleは使わない）

    expect(find.text('📱 アプリハブ'), findsOneWidget);
  });

  test('Store: 保存して読み込むと同じ内容が返る', () async {
    SharedPreferences.setMockInitialValues({});
    await Store.saveList('k', [
      {'text': '牛乳', 'done': true},
      {'text': '卵', 'done': false},
    ]);
    final back = await Store.loadList('k');
    expect(back.length, 2);
    expect((back.first as Map)['text'], '牛乳');
  });

  test('Store: 未保存キーは空リスト', () async {
    SharedPreferences.setMockInitialValues({});
    expect(await Store.loadList('none'), isEmpty);
  });

  test('TodoItem: JSON往復で内容が保たれる', () {
    final t = TodoItem('買い物', done: true);
    final back = TodoItem.fromJson(t.toJson());
    expect(back.text, '買い物');
    expect(back.done, true);
  });

  test('KakeiboEntry: JSON往復で日付・項目・金額が保たれる', () {
    final e = KakeiboEntry('2026/06/23', '食費', -1200);
    final back = KakeiboEntry.fromJson(e.toJson());
    expect(back.date, '2026/06/23');
    expect(back.label, '食費');
    expect(back.amount, -1200);
  });

  test('KakeiboEntry: 型が崩れた保存値でも落ちない（数値文字列/欠損）', () {
    final back = KakeiboEntry.fromJson({'date': 20260623, 'label': null, 'amount': '500'});
    expect(back.date, ''); // 文字列以外は空
    expect(back.label, '');
    expect(back.amount, 500); // 数値文字列はパースして採用
  });

  test('ToDo: 壊れた保存値が混ざっても落ちずに有効分だけ読む', () async {
    // 文字列(不正)とMap(正常)が混在したデータ
    SharedPreferences.setMockInitialValues({
      'todo': '["こわれた", {"text":"卵を買う","done":false}]',
    });
    final data = await Store.loadList('todo');
    final loaded = <TodoItem>[];
    for (final e in data) {
      final m = e is Map ? Map<String, dynamic>.from(e) : null;
      if (m != null) loaded.add(TodoItem.fromJson(m));
    }
    expect(loaded.length, 1);
    expect(loaded.first.text, '卵を買う');
  });
}

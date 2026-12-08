-- 001_add_primary_key_products_users.sql
-- 目的：为 CSV 裸导入的 products / users 两张表补主键
--
-- 背景：
--   products / users 是用 pandas 直接 to_sql 导入的，pandas 默认只推断类型，
--   不建主键、不建索引、不加非空约束，导致：
--     1) 数据库层面无法去重
--     2) join 时全表扫描
--     3) 无法用主键做幂等更新
--
-- 前置检查（执行前必须确认，否则 ALTER 会失败或数据被改坏）：
--   SELECT COUNT(*), COUNT(product_id), COUNT(DISTINCT product_id) FROM products;
--     -> 500 / 500 / 500，无 NULL、无重复
--   SELECT COUNT(*), COUNT(user_id), COUNT(DISTINCT user_id) FROM users;
--     -> 1000 / 1000 / 1000，无 NULL、无重复
--
-- 备份：JES/PROJECTS/电商数据分析助手/backup/products_users_<时间戳>.sql
-- 执行日期：2026-12-09

ALTER TABLE `products`
  MODIFY COLUMN `product_id` BIGINT NOT NULL,
  ADD PRIMARY KEY (`product_id`);

ALTER TABLE `users`
  MODIFY COLUMN `user_id` BIGINT NOT NULL,
  ADD PRIMARY KEY (`user_id`);

-- 执行后验证：
--   SHOW INDEX FROM products;   -- 应有 PRIMARY，唯一，列 product_id
--   SHOW INDEX FROM users;      -- 应有 PRIMARY，唯一，列 user_id
--   孤儿检查：
--   SELECT COUNT(*) FROM orders o LEFT JOIN products p ON o.product_id = p.product_id WHERE p.product_id IS NULL;
--   SELECT COUNT(*) FROM orders o LEFT JOIN users   u ON o.user_id    = u.user_id    WHERE u.user_id    IS NULL;

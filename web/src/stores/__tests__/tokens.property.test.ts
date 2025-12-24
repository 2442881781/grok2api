/**
 * Property Test: Token Filtering Consistency
 * Feature: vue-web-frontend, Property 5: Token Filtering Consistency
 * Validates: Requirements 3.7
 *
 * For any combination of filter settings (type, status, tag),
 * the displayed token list SHALL contain only tokens that match ALL active filter criteria.
 */

import { describe, it, expect, beforeEach } from 'vitest'
import fc from 'fast-check'
import { createPinia, setActivePinia } from 'pinia'
import { useTokensStore } from '../tokens'
import type { Token, TokenType, TokenStatus } from '@/types'

// Arbitraries for generating test data
const tokenTypeArb = fc.constantFrom<TokenType>('sso', 'ssoSuper')
const tokenStatusArb = fc.constantFrom<TokenStatus>('未使用', '正常', '限流中', '失效')
const tagArb = fc.string({ minLength: 1, maxLength: 20 }).filter(s => s.trim().length > 0)

// Generate a valid Token
const tokenArb = fc.record({
  token: fc.uuid(),
  token_type: tokenTypeArb,
  created_time: fc.option(fc.integer({ min: 0 }), { nil: null }),
  remaining_queries: fc.integer({ min: 0, max: 1000 }),
  heavy_remaining_queries: fc.integer({ min: 0, max: 500 }),
  status: tokenStatusArb,
  tags: fc.array(tagArb, { minLength: 0, maxLength: 5 }),
  note: fc.string({ maxLength: 100 })
}) as fc.Arbitrary<Token>

// Generate filter settings
const filterTypeArb = fc.constantFrom<'all' | TokenType>('all', 'sso', 'ssoSuper')
const filterStatusArb = fc.constantFrom<'all' | TokenStatus>('all', '未使用', '正常', '限流中', '失效')

describe('Property 5: Token Filtering Consistency', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  /**
   * Property: For any list of tokens and any filter combination,
   * all filtered tokens must match ALL active filter criteria
   */
  it('should filter tokens matching ALL active filter criteria', () => {
    fc.assert(
      fc.property(
        fc.array(tokenArb, { minLength: 0, maxLength: 50 }),
        filterTypeArb,
        filterStatusArb,
        (tokenList, filterType, filterStatus) => {
          const store = useTokensStore()

          // Set tokens directly (bypassing API)
          store.tokens = tokenList

          // Apply filters
          store.setFilters({
            type: filterType,
            status: filterStatus,
            tag: '' // No tag filter for this test
          })

          // Get filtered results
          const filtered = store.filteredTokens

          // Verify all filtered tokens match ALL criteria
          for (const token of filtered) {
            // Check type filter
            if (filterType !== 'all') {
              expect(token.token_type).toBe(filterType)
            }
            // Check status filter
            if (filterStatus !== 'all') {
              expect(token.status).toBe(filterStatus)
            }
          }

          // Verify no matching tokens were excluded
          const expectedCount = tokenList.filter((t) => {
            if (filterType !== 'all' && t.token_type !== filterType) return false
            if (filterStatus !== 'all' && t.status !== filterStatus) return false
            return true
          }).length

          expect(filtered.length).toBe(expectedCount)

          return true
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Tag filter should only include tokens with the specified tag
   */
  it('should filter tokens by tag correctly', () => {
    fc.assert(
      fc.property(
        fc.array(tokenArb, { minLength: 1, maxLength: 30 }),
        tagArb,
        (tokenList, filterTag) => {
          const store = useTokensStore()

          // Ensure at least some tokens have the filter tag
          const modifiedTokens = tokenList.map((t, i) => ({
            ...t,
            tags: i % 3 === 0 ? [...t.tags, filterTag] : t.tags
          }))

          store.tokens = modifiedTokens

          // Apply tag filter
          store.setFilters({
            type: 'all',
            status: 'all',
            tag: filterTag
          })

          const filtered = store.filteredTokens

          // All filtered tokens must have the tag
          for (const token of filtered) {
            expect(token.tags).toContain(filterTag)
          }

          // Count expected matches
          const expectedCount = modifiedTokens.filter((t) =>
            t.tags.includes(filterTag)
          ).length

          expect(filtered.length).toBe(expectedCount)

          return true
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Combined filters (type + status + tag) should be conjunctive (AND)
   */
  it('should apply all filters conjunctively', () => {
    fc.assert(
      fc.property(
        fc.array(tokenArb, { minLength: 5, maxLength: 30 }),
        filterTypeArb,
        filterStatusArb,
        tagArb,
        (tokenList, filterType, filterStatus, filterTag) => {
          const store = useTokensStore()

          // Ensure variety in tokens
          const modifiedTokens = tokenList.map((t, i) => ({
            ...t,
            tags: i % 2 === 0 ? [...t.tags, filterTag] : t.tags
          }))

          store.tokens = modifiedTokens

          // Apply all filters
          store.setFilters({
            type: filterType,
            status: filterStatus,
            tag: filterTag
          })

          const filtered = store.filteredTokens

          // Verify ALL criteria are met for each filtered token
          for (const token of filtered) {
            if (filterType !== 'all') {
              expect(token.token_type).toBe(filterType)
            }
            if (filterStatus !== 'all') {
              expect(token.status).toBe(filterStatus)
            }
            expect(token.tags).toContain(filterTag)
          }

          // Verify count matches manual filtering
          const expectedCount = modifiedTokens.filter((t) => {
            if (filterType !== 'all' && t.token_type !== filterType) return false
            if (filterStatus !== 'all' && t.status !== filterStatus) return false
            if (!t.tags.includes(filterTag)) return false
            return true
          }).length

          expect(filtered.length).toBe(expectedCount)

          return true
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Empty tag filter should not filter by tag
   */
  it('should not filter by tag when tag filter is empty', () => {
    fc.assert(
      fc.property(
        fc.array(tokenArb, { minLength: 0, maxLength: 30 }),
        filterTypeArb,
        filterStatusArb,
        (tokenList, filterType, filterStatus) => {
          const store = useTokensStore()
          store.tokens = tokenList

          // Apply filters with empty tag
          store.setFilters({
            type: filterType,
            status: filterStatus,
            tag: ''
          })

          const filtered = store.filteredTokens

          // Count should match filtering without tag
          const expectedCount = tokenList.filter((t) => {
            if (filterType !== 'all' && t.token_type !== filterType) return false
            if (filterStatus !== 'all' && t.status !== filterStatus) return false
            return true
          }).length

          expect(filtered.length).toBe(expectedCount)

          return true
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: 'all' filter should not exclude any tokens for that criterion
   */
  it('should not filter when all filters are set to "all"', () => {
    fc.assert(
      fc.property(
        fc.array(tokenArb, { minLength: 0, maxLength: 50 }),
        (tokenList) => {
          const store = useTokensStore()
          store.tokens = tokenList

          // Set all filters to 'all'
          store.setFilters({
            type: 'all',
            status: 'all',
            tag: ''
          })

          const filtered = store.filteredTokens

          // All tokens should be included
          expect(filtered.length).toBe(tokenList.length)

          return true
        }
      ),
      { numRuns: 100 }
    )
  })
})

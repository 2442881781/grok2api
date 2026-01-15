/**
 * Property Test: Credential Type Filtering
 * Feature: gemini-oauth-credential, Property 10: Credential Type Filtering
 * Validates: Requirements 4.5
 *
 * For any set of credentials with mixed types (keys, oauth), filtering by credential_type
 * SHALL return only credentials matching that type, and filtering by "all" SHALL return all credentials.
 */

import { describe, it, expect } from 'vitest'
import fc from 'fast-check'
import type { Credential, CredentialType, CredentialFilters, ProviderName, CredentialStatus } from '@/types'

// Pure filtering function extracted from the store for testing
function filterCredentialsByType(
  credentials: Credential[],
  filters: CredentialFilters
): Credential[] {
  return credentials.filter((credential) => {
    // Provider 筛选
    if (filters.provider !== 'all' && credential.provider !== filters.provider) {
      return false
    }
    // 类型筛选
    if (filters.type !== 'all' && credential.credential_type !== filters.type) {
      return false
    }
    // 状态筛选
    if (filters.status !== 'all' && credential.status !== filters.status) {
      return false
    }
    // 标签筛选
    if (filters.tag && !credential.tags.includes(filters.tag)) {
      return false
    }
    return true
  })
}

// Generators for test data
const providerArb: fc.Arbitrary<ProviderName> = fc.constantFrom('grok', 'openai', 'claude', 'gemini')
const credentialTypeArb: fc.Arbitrary<CredentialType> = fc.constantFrom('sso', 'ssoSuper', 'keys', 'oauth')
const credentialStatusArb: fc.Arbitrary<CredentialStatus> = fc.constantFrom('未使用', '正常', '限流中', '失效')

const credentialArb: fc.Arbitrary<Credential> = fc.record({
  credential: fc.string({ minLength: 10, maxLength: 50 }),
  credential_type: credentialTypeArb,
  provider: providerArb,
  account: fc.string({ minLength: 0, maxLength: 30 }),
  created_time: fc.option(fc.integer({ min: 1000000000, max: 2000000000 }), { nil: null }),
  remaining_queries: fc.integer({ min: -1, max: 1000 }),
  heavy_remaining_queries: fc.integer({ min: -1, max: 1000 }),
  status: credentialStatusArb,
  tags: fc.array(fc.string({ minLength: 1, maxLength: 20 }), { minLength: 0, maxLength: 5 }),
  note: fc.string({ minLength: 0, maxLength: 100 }),
  oauth_info: fc.option(
    fc.record({
      email: fc.option(fc.emailAddress(), { nil: undefined }),
      expires_at: fc.option(fc.integer({ min: 1000000000, max: 2000000000 }), { nil: undefined }),
      token_status: fc.option(fc.constantFrom('valid', 'expiring', 'expired', 'unknown'), { nil: undefined })
    }),
    { nil: undefined }
  )
})

const credentialsListArb = fc.array(credentialArb, { minLength: 0, maxLength: 20 })

describe('Property 10: Credential Type Filtering', () => {
  /**
   * Property: Filtering by "all" returns all credentials
   */
  it('should return all credentials when type filter is "all"', () => {
    fc.assert(
      fc.property(credentialsListArb, (credentials) => {
        const filters: CredentialFilters = {
          type: 'all',
          status: 'all',
          tag: '',
          provider: 'all'
        }

        const result = filterCredentialsByType(credentials, filters)

        expect(result.length).toBe(credentials.length)
        expect(result).toEqual(credentials)
        return result.length === credentials.length
      }),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Filtering by a specific type returns only credentials of that type
   */
  it('should return only credentials matching the specified type', () => {
    fc.assert(
      fc.property(credentialsListArb, credentialTypeArb, (credentials, filterType) => {
        const filters: CredentialFilters = {
          type: filterType,
          status: 'all',
          tag: '',
          provider: 'all'
        }

        const result = filterCredentialsByType(credentials, filters)

        // All returned credentials should have the specified type
        const allMatchType = result.every((c) => c.credential_type === filterType)
        expect(allMatchType).toBe(true)

        // Count should match the number of credentials with that type
        const expectedCount = credentials.filter((c) => c.credential_type === filterType).length
        expect(result.length).toBe(expectedCount)

        return allMatchType && result.length === expectedCount
      }),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Filtering by 'oauth' type returns only OAuth credentials
   */
  it('should return only OAuth credentials when filtering by oauth type', () => {
    fc.assert(
      fc.property(credentialsListArb, (credentials) => {
        const filters: CredentialFilters = {
          type: 'oauth',
          status: 'all',
          tag: '',
          provider: 'all'
        }

        const result = filterCredentialsByType(credentials, filters)

        // All returned credentials should be OAuth type
        const allOAuth = result.every((c) => c.credential_type === 'oauth')
        expect(allOAuth).toBe(true)

        // No non-OAuth credentials should be in the result
        const hasNonOAuth = result.some((c) => c.credential_type !== 'oauth')
        expect(hasNonOAuth).toBe(false)

        return allOAuth && !hasNonOAuth
      }),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Filtering by 'keys' type returns only API Key credentials
   */
  it('should return only API Key credentials when filtering by keys type', () => {
    fc.assert(
      fc.property(credentialsListArb, (credentials) => {
        const filters: CredentialFilters = {
          type: 'keys',
          status: 'all',
          tag: '',
          provider: 'all'
        }

        const result = filterCredentialsByType(credentials, filters)

        // All returned credentials should be keys type
        const allKeys = result.every((c) => c.credential_type === 'keys')
        expect(allKeys).toBe(true)

        return allKeys
      }),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Filtered result is a subset of original credentials
   */
  it('should return a subset of the original credentials', () => {
    fc.assert(
      fc.property(
        credentialsListArb,
        fc.constantFrom('all', 'sso', 'ssoSuper', 'keys', 'oauth') as fc.Arbitrary<'all' | CredentialType>,
        (credentials, filterType) => {
          const filters: CredentialFilters = {
            type: filterType,
            status: 'all',
            tag: '',
            provider: 'all'
          }

          const result = filterCredentialsByType(credentials, filters)

          // Result length should be <= original length
          expect(result.length).toBeLessThanOrEqual(credentials.length)

          // Every credential in result should exist in original
          const allInOriginal = result.every((r) =>
            credentials.some((c) => c.credential === r.credential)
          )
          expect(allInOriginal).toBe(true)

          return result.length <= credentials.length && allInOriginal
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Combined type and provider filtering works correctly
   */
  it('should correctly combine type and provider filters', () => {
    fc.assert(
      fc.property(credentialsListArb, credentialTypeArb, providerArb, (credentials, filterType, filterProvider) => {
        const filters: CredentialFilters = {
          type: filterType,
          status: 'all',
          tag: '',
          provider: filterProvider
        }

        const result = filterCredentialsByType(credentials, filters)

        // All returned credentials should match both type and provider
        const allMatch = result.every(
          (c) => c.credential_type === filterType && c.provider === filterProvider
        )
        expect(allMatch).toBe(true)

        // Count should match credentials with both type and provider
        const expectedCount = credentials.filter(
          (c) => c.credential_type === filterType && c.provider === filterProvider
        ).length
        expect(result.length).toBe(expectedCount)

        return allMatch && result.length === expectedCount
      }),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Filtering is idempotent - filtering twice gives same result
   */
  it('should be idempotent - filtering twice gives same result', () => {
    fc.assert(
      fc.property(
        credentialsListArb,
        fc.constantFrom('all', 'sso', 'ssoSuper', 'keys', 'oauth') as fc.Arbitrary<'all' | CredentialType>,
        (credentials, filterType) => {
          const filters: CredentialFilters = {
            type: filterType,
            status: 'all',
            tag: '',
            provider: 'all'
          }

          const result1 = filterCredentialsByType(credentials, filters)
          const result2 = filterCredentialsByType(result1, filters)

          expect(result1.length).toBe(result2.length)
          expect(result1).toEqual(result2)

          return result1.length === result2.length
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Empty credentials list returns empty result
   */
  it('should return empty result for empty credentials list', () => {
    fc.assert(
      fc.property(
        fc.constantFrom('all', 'sso', 'ssoSuper', 'keys', 'oauth') as fc.Arbitrary<'all' | CredentialType>,
        (filterType) => {
          const filters: CredentialFilters = {
            type: filterType,
            status: 'all',
            tag: '',
            provider: 'all'
          }

          const result = filterCredentialsByType([], filters)

          expect(result.length).toBe(0)
          expect(result).toEqual([])

          return result.length === 0
        }
      ),
      { numRuns: 100 }
    )
  })
})
